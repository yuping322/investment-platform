"""Evaluation freeze: the complete, content-addressed identity of one
admission evaluation (docs §8.2). Any input change produces a new
`freeze_id`; writing the same `freeze_id` twice with different content
fails instead of overwriting.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from ..artifacts import sha256_json

_LOCKED_DISTRIBUTIONS: tuple[str, ...] = ("quant-core", "{{core_package}}", "{{extension_package}}")


def dependency_lock_sha256() -> str:
    """Hash of the currently-installed versions of quant-core and this
    project's own two distributions. Not a separate lock *file* -- the
    freeze reads the real installed environment, so a version drift
    between two runs is caught the same way any other input drift is
    (a different freeze_id), without a project needing to hand-maintain a
    lock file just for this template's fixture chain.
    """
    import importlib.metadata

    versions: dict[str, str | None] = {}
    for name in _LOCKED_DISTRIBUTIONS:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    return sha256_json(versions)


@dataclass(frozen=True)
class EvaluationFreezeRecord:
    freeze_id: str
    strategy_id: str
    strategy_version: str
    card_sha256: str
    profile_sha256: str
    rule_set_id: str
    rule_set_sha256: str
    metrics_version: str
    period_spec_id: str
    period_spec_sha256: str
    data_release_sha256: str
    strategy_package_sha256: str
    dependency_lock_sha256: str
    base_portfolio: str
    created_at: str
    schema_version: str = "evaluation_freeze/1.0"

    def payload(self) -> dict:
        return asdict(self)


class FreezeConflictError(ValueError):
    pass


def build_freeze(
    *,
    strategy_id: str, strategy_version: str, card_sha256: str, profile_sha256: str,
    rule_set_id: str, rule_set_sha256: str, metrics_version: str, period_spec_id: str,
    period_spec_sha256: str, data_release_sha256: str, strategy_package_sha256: str,
    dependency_lock_sha256: str, base_portfolio: str = "none",
    created_at: datetime | None = None,
) -> EvaluationFreezeRecord:
    identity = {
        "strategy_id": strategy_id, "strategy_version": strategy_version,
        "card_sha256": card_sha256, "profile_sha256": profile_sha256,
        "rule_set_id": rule_set_id, "rule_set_sha256": rule_set_sha256,
        "metrics_version": metrics_version, "period_spec_id": period_spec_id,
        "period_spec_sha256": period_spec_sha256, "data_release_sha256": data_release_sha256,
        "strategy_package_sha256": strategy_package_sha256,
        "dependency_lock_sha256": dependency_lock_sha256, "base_portfolio": base_portfolio,
    }
    freeze_id = sha256_json(identity)[:24]
    return EvaluationFreezeRecord(
        freeze_id=freeze_id, **identity,
        created_at=(created_at or datetime.now(timezone.utc)).isoformat(),
    )


def persist_freeze(record: EvaluationFreezeRecord, admission_root: Path) -> Path:
    path = admission_root / f"freeze_id={record.freeze_id}" / "evaluation_freeze_record.json"
    if path.exists():
        existing = json.loads(path.read_text(encoding="utf-8"))
        comparable_existing = {k: v for k, v in existing.items() if k != "created_at"}
        comparable_new = {k: v for k, v in record.payload().items() if k != "created_at"}
        if comparable_existing != comparable_new:
            raise FreezeConflictError(
                f"freeze_id {record.freeze_id} already recorded with different content"
            )
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record.payload(), indent=2, sort_keys=True), encoding="utf-8")
    return path


def load_freeze(admission_root: Path, freeze_id: str) -> EvaluationFreezeRecord:
    path = admission_root / f"freeze_id={freeze_id}" / "evaluation_freeze_record.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    return EvaluationFreezeRecord(**payload)
