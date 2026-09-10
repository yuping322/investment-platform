"""Decision ledger and threshold-deferral registry.

docs §5.3 (three-track ledger, machine-queryable), §9 (deferral must be
declared in advance, carry an owner and an expiry, and automatically become
`Reject` once expired -- never silently renewed).
"""

from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from .judge import AdmissionJudgment

LEDGER_FIELDS = (
    "trade_date", "strategy_id", "strategy_version", "freeze_id", "engineering_status",
    "data_status", "admission_decision", "reason_codes",
)


def append_decision(
    *, project_root: Path, admission_root: str, trade_date: str, freeze_id: str,
    judgment: AdmissionJudgment,
) -> Path:
    path = project_root / admission_root / "decision_ledger.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not path.exists()
    with path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=LEDGER_FIELDS)
        if is_new:
            writer.writeheader()
        writer.writerow({
            "trade_date": trade_date, "strategy_id": judgment.strategy_id,
            "strategy_version": judgment.strategy_version, "freeze_id": freeze_id,
            "engineering_status": judgment.engineering_status, "data_status": judgment.data_status,
            "admission_decision": judgment.admission_decision,
            "reason_codes": ";".join(judgment.reason_codes),
        })
    return path


def read_ledger(project_root: Path, admission_root: str) -> list[dict]:
    path = project_root / admission_root / "decision_ledger.csv"
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


@dataclass(frozen=True)
class DeferredThreshold:
    strategy_id: str
    strategy_version: str
    gate_name: str
    owner: str
    declared_at: str
    expires_at: str
    reason: str


class DeferralNotDeclaredInAdvanceError(ValueError):
    pass


def _deferred_thresholds_path(project_root: Path, admission_root: str) -> Path:
    return project_root / admission_root / "deferred_thresholds.json"


def declare_deferral(
    *, project_root: Path, admission_root: str, strategy_id: str, strategy_version: str,
    gate_name: str, owner: str, expires_at: str, reason: str, declared_at: datetime | None = None,
) -> DeferredThreshold:
    entry = DeferredThreshold(
        strategy_id=strategy_id, strategy_version=strategy_version, gate_name=gate_name,
        owner=owner, declared_at=(declared_at or datetime.now(timezone.utc)).isoformat(),
        expires_at=expires_at, reason=reason,
    )
    path = _deferred_thresholds_path(project_root, admission_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    entries = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    entries.append(asdict(entry))
    path.write_text(json.dumps(entries, indent=2, sort_keys=True), encoding="utf-8")
    return entry


def list_deferred_thresholds(project_root: Path, admission_root: str) -> list[DeferredThreshold]:
    path = _deferred_thresholds_path(project_root, admission_root)
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [DeferredThreshold(**item) for item in raw]


def active_deferred_gates(
    project_root: Path, admission_root: str, strategy_id: str, strategy_version: str,
    *, now: datetime | None = None,
) -> frozenset[str]:
    """Gate names with a currently-unexpired deferral for this strategy.

    A deferral must have been declared *before* the run it applies to --
    this function only reports what is already on record; it never accepts
    a new declaration, so a run cannot retroactively defer a gate it just
    failed.
    """
    current = now or datetime.now(timezone.utc)
    active: set[str] = set()
    for entry in list_deferred_thresholds(project_root, admission_root):
        if entry.strategy_id != strategy_id or entry.strategy_version != strategy_version:
            continue
        if datetime.fromisoformat(entry.expires_at) > current:
            active.add(entry.gate_name)
    return frozenset(active)


def expired_deferrals(
    project_root: Path, admission_root: str, *, now: datetime | None = None,
) -> list[DeferredThreshold]:
    current = now or datetime.now(timezone.utc)
    return [
        entry for entry in list_deferred_thresholds(project_root, admission_root)
        if datetime.fromisoformat(entry.expires_at) <= current
    ]
