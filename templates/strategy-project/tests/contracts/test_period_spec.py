from __future__ import annotations

from pathlib import Path

import pytest

from {{core_package}}.admission.period_spec import (
    LockboxAlreadyUsedError,
    load_period_spec,
    register_lockbox_use,
)


def test_loads_fixture_period_spec() -> None:
    spec = load_period_spec("fixture_periods")
    assert spec.spec_id == "fixture_periods/1.0"
    assert spec.boundary_convention
    assert len(spec.validation) == 2
    assert len(spec.lockbox) == 2


def test_unknown_period_spec_raises() -> None:
    from {{core_package}}.admission.period_spec import PeriodSpecError

    with pytest.raises(PeriodSpecError):
        load_period_spec("does_not_exist")


def test_lockbox_is_one_time_use(tmp_path: Path) -> None:
    register_lockbox_use(
        project_root=tmp_path, admission_root="var/admission", strategy_id="s",
        strategy_version="v1", spec_id="periods/1.0", reason="first unblind",
    )
    with pytest.raises(LockboxAlreadyUsedError):
        register_lockbox_use(
            project_root=tmp_path, admission_root="var/admission", strategy_id="s",
            strategy_version="v1", spec_id="periods/1.0", reason="trying again",
        )


def test_lockbox_reuse_succeeds_with_an_override_reference(tmp_path: Path) -> None:
    register_lockbox_use(
        project_root=tmp_path, admission_root="var/admission", strategy_id="s",
        strategy_version="v1", spec_id="periods/1.0", reason="first unblind",
    )
    path = register_lockbox_use(
        project_root=tmp_path, admission_root="var/admission", strategy_id="s",
        strategy_version="v1", spec_id="periods/1.0", reason="approved re-assessment",
        override_evidence_ref="EVID-001",
    )
    assert path.exists()


def test_different_strategy_versions_have_independent_lockbox_usage(tmp_path: Path) -> None:
    register_lockbox_use(
        project_root=tmp_path, admission_root="var/admission", strategy_id="s",
        strategy_version="v1", spec_id="periods/1.0", reason="v1 unblind",
    )
    # v2 is a different identity -> not blocked by v1's usage
    path = register_lockbox_use(
        project_root=tmp_path, admission_root="var/admission", strategy_id="s",
        strategy_version="v2", spec_id="periods/1.0", reason="v2 unblind",
    )
    assert path.exists()
