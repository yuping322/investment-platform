"""11-state lifecycle machine. Only a verified `ApprovalRecord` can move a
strategy between states; a `Promote`/`Watch`/`Reject` judgment is a
recommendation, never a state mutation (docs §11.1-11.2).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .approval import ApprovalRecord, verify_approval

LIFECYCLE_STATES: frozenset[str] = frozenset({
    "draft", "registered", "import_validation", "admission_validated",
    "paper", "shadow", "small_live", "scale", "degrade", "retired", "rejected",
})

TRANSITIONS: dict[str, frozenset[str]] = {
    "draft": frozenset({"registered", "rejected"}),
    "registered": frozenset({"import_validation", "rejected"}),
    "import_validation": frozenset({"admission_validated", "rejected"}),
    "admission_validated": frozenset({"paper", "rejected"}),
    "paper": frozenset({"shadow", "degrade", "retired"}),
    "shadow": frozenset({"small_live", "degrade", "retired"}),
    "small_live": frozenset({"scale", "degrade", "retired"}),
    "scale": frozenset({"degrade", "retired"}),
    "degrade": frozenset({"paper", "shadow", "retired"}),
    "rejected": frozenset(),
    "retired": frozenset(),
}


class IllegalTransitionError(ValueError):
    pass


class UnverifiedApprovalError(ValueError):
    pass


class StaleFromStateError(ValueError):
    """The approval's from_state does not match the strategy's current state."""


def legal_transition(from_state: str, to_state: str) -> bool:
    return to_state in TRANSITIONS.get(from_state, frozenset())


def _state_pointer_path(project_root: Path, lifecycle_root: str, strategy_id: str, strategy_version: str) -> Path:
    return project_root / lifecycle_root / "state" / f"{strategy_id}__{strategy_version}.json"


def current_state(
    project_root: Path, lifecycle_root: str, strategy_id: str, strategy_version: str
) -> str:
    path = _state_pointer_path(project_root, lifecycle_root, strategy_id, strategy_version)
    if not path.exists():
        return "draft"
    return json.loads(path.read_text(encoding="utf-8"))["state"]


def _approvals_dir(project_root: Path, lifecycle_root: str) -> Path:
    return project_root / lifecycle_root / "approvals"


def apply_transition(
    *, project_root: Path, lifecycle_root: str, approval: ApprovalRecord, now: datetime | None = None
) -> Path:
    """Verify and record one state transition. Returns the approval record path.

    Raises rather than silently no-ops on any of: illegal transition shape,
    unverified/expired signature, or a from_state that does not match the
    strategy's actual current state (a stale or replayed approval).
    """
    if not legal_transition(approval.from_state, approval.to_state):
        raise IllegalTransitionError(
            f"{approval.from_state} -> {approval.to_state} is not a legal transition"
        )
    reasons = verify_approval(approval, now=now)
    if reasons:
        raise UnverifiedApprovalError(f"approval failed verification: {reasons}")

    actual_current = current_state(
        project_root, lifecycle_root, approval.strategy_id, approval.strategy_version
    )
    if actual_current != approval.from_state:
        raise StaleFromStateError(
            f"approval declares from_state={approval.from_state!r} but strategy is "
            f"actually in {actual_current!r}"
        )

    approvals_dir = _approvals_dir(project_root, lifecycle_root)
    approvals_dir.mkdir(parents=True, exist_ok=True)
    record_path = approvals_dir / f"{approval.decision_hash}.json"
    if record_path.exists():
        existing = json.loads(record_path.read_text(encoding="utf-8"))
        if existing != approval.payload():
            raise ValueError(f"approval {approval.decision_hash} already recorded with different content")
    else:
        record_path.write_text(
            json.dumps(approval.payload(), indent=2, sort_keys=True, default=str), encoding="utf-8"
        )

    pointer_path = _state_pointer_path(
        project_root, lifecycle_root, approval.strategy_id, approval.strategy_version
    )
    pointer_path.parent.mkdir(parents=True, exist_ok=True)
    pointer_path.write_text(
        json.dumps({
            "state": approval.to_state,
            "decision_hash": approval.decision_hash,
            "updated_at": (now or datetime.now(timezone.utc)).isoformat(),
        }, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return record_path
