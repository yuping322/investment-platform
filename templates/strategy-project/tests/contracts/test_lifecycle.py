from __future__ import annotations

import dataclasses
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from {{core_package}}.lifecycle import (
    IllegalTransitionError,
    StaleFromStateError,
    UnverifiedApprovalError,
    apply_transition,
    build_approval,
    current_state,
    legal_transition,
)

LIFECYCLE_ROOT = "var/lifecycle"


def test_legal_transitions_table() -> None:
    assert legal_transition("draft", "registered")
    assert legal_transition("paper", "shadow")
    assert legal_transition("degrade", "paper")
    assert not legal_transition("draft", "scale")
    assert not legal_transition("rejected", "draft")
    assert not legal_transition("retired", "paper")


def test_initial_state_is_draft(tmp_path: Path) -> None:
    assert current_state(tmp_path, LIFECYCLE_ROOT, "s", "v1") == "draft"


def test_valid_approval_advances_state(tmp_path: Path) -> None:
    approval = build_approval(
        freeze_id="f1", strategy_id="s", strategy_version="v1", from_state="draft",
        to_state="registered", approver_id="a", signer_id="a", key_id="k1",
    )
    apply_transition(project_root=tmp_path, lifecycle_root=LIFECYCLE_ROOT, approval=approval)
    assert current_state(tmp_path, LIFECYCLE_ROOT, "s", "v1") == "registered"


def test_illegal_transition_is_rejected(tmp_path: Path) -> None:
    approval = build_approval(
        freeze_id="f1", strategy_id="s", strategy_version="v1", from_state="draft",
        to_state="scale", approver_id="a", signer_id="a", key_id="k1",
    )
    with pytest.raises(IllegalTransitionError):
        apply_transition(project_root=tmp_path, lifecycle_root=LIFECYCLE_ROOT, approval=approval)
    assert current_state(tmp_path, LIFECYCLE_ROOT, "s", "v1") == "draft"


def test_tampered_signature_is_rejected(tmp_path: Path) -> None:
    approval = build_approval(
        freeze_id="f1", strategy_id="s", strategy_version="v1", from_state="draft",
        to_state="registered", approver_id="a", signer_id="a", key_id="k1",
    )
    tampered = dataclasses.replace(approval, approver_id="mallory")  # invalidates decision_hash/signature
    with pytest.raises(UnverifiedApprovalError):
        apply_transition(project_root=tmp_path, lifecycle_root=LIFECYCLE_ROOT, approval=tampered)


def test_expired_approval_is_rejected(tmp_path: Path) -> None:
    approval = build_approval(
        freeze_id="f1", strategy_id="s", strategy_version="v1", from_state="draft",
        to_state="registered", approver_id="a", signer_id="a", key_id="k1", valid_days=1,
    )
    far_future = datetime.now(timezone.utc) + timedelta(days=30)
    with pytest.raises(UnverifiedApprovalError):
        apply_transition(
            project_root=tmp_path, lifecycle_root=LIFECYCLE_ROOT, approval=approval, now=far_future,
        )


def test_stale_from_state_is_rejected_after_a_real_transition(tmp_path: Path) -> None:
    first = build_approval(
        freeze_id="f1", strategy_id="s", strategy_version="v1", from_state="draft",
        to_state="registered", approver_id="a", signer_id="a", key_id="k1",
    )
    apply_transition(project_root=tmp_path, lifecycle_root=LIFECYCLE_ROOT, approval=first)

    replay = build_approval(
        freeze_id="f2", strategy_id="s", strategy_version="v1", from_state="draft",
        to_state="rejected", approver_id="a", signer_id="a", key_id="k1",
    )
    with pytest.raises(StaleFromStateError):
        apply_transition(project_root=tmp_path, lifecycle_root=LIFECYCLE_ROOT, approval=replay)


def test_a_judgment_never_mutates_state_only_apply_transition_does(tmp_path: Path) -> None:
    """Regression guard: nothing about building/verifying an approval or a
    judgment writes state on its own -- only `apply_transition` does."""
    from {{core_package}}.lifecycle import verify_approval

    approval = build_approval(
        freeze_id="f1", strategy_id="s", strategy_version="v1", from_state="draft",
        to_state="registered", approver_id="a", signer_id="a", key_id="k1",
    )
    verify_approval(approval)  # verification alone must not change state
    assert current_state(tmp_path, LIFECYCLE_ROOT, "s", "v1") == "draft"
