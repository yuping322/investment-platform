"""Versioned period-splitting contract.

docs strategy-admission-framework.md §7: boundary ownership must be
explicit, lockbox is one-time-use, parameters must never be backfilled
after unblinding.
"""

from __future__ import annotations

import importlib.resources
import json
from dataclasses import dataclass
from pathlib import Path

import yaml

from ..artifacts import sha256_json

EXTENSION_PACKAGE = "{{extension_package}}"


@dataclass(frozen=True)
class PeriodSpec:
    spec_id: str
    research: tuple[str, str]
    validation: tuple[str, str]
    lockbox: tuple[str, str]
    forward_start: str
    boundary_convention: str
    sha256: str
    raw: dict


class PeriodSpecError(ValueError):
    pass


def load_period_spec(name: str) -> PeriodSpec:
    try:
        text = (
            importlib.resources.files(EXTENSION_PACKAGE)
            .joinpath(f"resources/period_specs/{name}.yaml")
            .read_text(encoding="utf-8")
        )
    except FileNotFoundError as exc:
        raise PeriodSpecError(f"unknown period_spec {name!r}") from exc
    payload = yaml.safe_load(text)
    if not isinstance(payload, dict):
        raise PeriodSpecError(f"period_spec {name!r} must be a mapping")
    required = ("spec_id", "research", "validation", "lockbox", "forward_start", "boundary_convention")
    missing = [key for key in required if key not in payload]
    if missing:
        raise PeriodSpecError(f"period_spec {name!r} missing required fields: {missing}")
    digest = sha256_json(payload)
    return PeriodSpec(
        spec_id=str(payload["spec_id"]),
        research=tuple(payload["research"]),
        validation=tuple(payload["validation"]),
        lockbox=tuple(payload["lockbox"]),
        forward_start=str(payload["forward_start"]),
        boundary_convention=str(payload["boundary_convention"]),
        sha256=digest,
        raw=payload,
    )


class LockboxAlreadyUsedError(ValueError):
    pass


def _lockbox_usage_path(project_root: Path, admission_root: str, key: str) -> Path:
    import hashlib

    key_hash = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
    return project_root / admission_root / "lockbox_usage" / f"{key_hash}.json"


def lockbox_key(strategy_id: str, strategy_version: str, spec_id: str) -> str:
    return f"{strategy_id}@{strategy_version}@{spec_id}"


def register_lockbox_use(
    *,
    project_root: Path,
    admission_root: str,
    strategy_id: str,
    strategy_version: str,
    spec_id: str,
    reason: str,
    override_evidence_ref: str | None = None,
) -> Path:
    """Register a one-time lockbox unblinding.

    A second call with the same (strategy_id, strategy_version, spec_id)
    fails unless `override_evidence_ref` is given -- a reference to an
    external, already-verified re-assessment approval. This function does
    not itself verify that reference (that is `lifecycle.verify_approval`'s
    job); it only refuses to silently re-use a lockbox without one being
    named.
    """
    key = lockbox_key(strategy_id, strategy_version, spec_id)
    path = _lockbox_usage_path(project_root, admission_root, key)
    if path.exists() and override_evidence_ref is None:
        raise LockboxAlreadyUsedError(
            f"lockbox already unblinded for {key}; a second use requires an "
            f"override_evidence_ref naming an approved re-assessment"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    entries: list[dict] = []
    if path.exists():
        entries = json.loads(path.read_text(encoding="utf-8"))
    entries.append({
        "reason": reason,
        "override_evidence_ref": override_evidence_ref,
    })
    path.write_text(json.dumps(entries, indent=2, sort_keys=True), encoding="utf-8")
    return path
