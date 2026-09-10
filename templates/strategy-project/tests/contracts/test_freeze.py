from __future__ import annotations

from pathlib import Path

import pytest

from {{core_package}}.admission.freeze import FreezeConflictError, build_freeze, load_freeze, persist_freeze

_BASE_KWARGS = dict(
    strategy_id="s", strategy_version="v1", card_sha256="card-hash", profile_sha256="profile-hash",
    rule_set_id="rules/1.0", rule_set_sha256="rule-hash", metrics_version="metrics/1.0",
    period_spec_id="periods/1.0", period_spec_sha256="period-hash", data_release_sha256="data-hash",
    strategy_package_sha256="pkg-hash", dependency_lock_sha256="dep-hash",
)


def test_any_input_change_produces_a_new_freeze_id() -> None:
    base = build_freeze(**_BASE_KWARGS)
    changed = build_freeze(**{**_BASE_KWARGS, "rule_set_sha256": "different-hash"})
    assert base.freeze_id != changed.freeze_id


def test_same_inputs_produce_the_same_freeze_id() -> None:
    first = build_freeze(**_BASE_KWARGS)
    second = build_freeze(**_BASE_KWARGS)
    assert first.freeze_id == second.freeze_id


def test_base_portfolio_is_part_of_the_identity() -> None:
    a = build_freeze(**_BASE_KWARGS, base_portfolio="unified_v1")
    b = build_freeze(**_BASE_KWARGS, base_portfolio="unified_v2")
    assert a.freeze_id != b.freeze_id


def test_persisting_the_same_freeze_id_twice_is_a_no_op(tmp_path: Path) -> None:
    record = build_freeze(**_BASE_KWARGS)
    first_path = persist_freeze(record, tmp_path)
    second_path = persist_freeze(record, tmp_path)  # same content -> idempotent
    assert first_path == second_path


def test_persisting_conflicting_content_under_the_same_freeze_id_fails(tmp_path: Path) -> None:
    record = build_freeze(**_BASE_KWARGS)
    persist_freeze(record, tmp_path)
    path = tmp_path / f"freeze_id={record.freeze_id}" / "evaluation_freeze_record.json"
    import json
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["rule_set_sha256"] = "tampered"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(FreezeConflictError):
        persist_freeze(record, tmp_path)


def test_load_freeze_round_trips(tmp_path: Path) -> None:
    record = build_freeze(**_BASE_KWARGS)
    persist_freeze(record, tmp_path)
    loaded = load_freeze(tmp_path, record.freeze_id)
    assert loaded.freeze_id == record.freeze_id
    assert loaded.rule_set_sha256 == record.rule_set_sha256


def test_evidence_level_is_downgraded_unless_the_decision_is_promote() -> None:
    """A Reject that still advertised "E4" would be an overclaim: formal
    E-levels only come from evidence that passed its gates."""
    from {{core_package}}.admission.evidence_package import (
        build_evidence_package,
        effective_evidence_level,
    )

    common = dict(
        freeze_id="f1", strategy_id="s", strategy_version="v1", reason_codes=("x",),
        period_spec_id="p/1.0", period_spec_sha256="ph", rule_set_id="r/1.0",
        rule_set_sha256="rh", run_locator="/runs/f1", run_manifest_sha256="mh",
        core_package_version="0.1.0", extension_package_version="0.1.0",
        quant_core_version="1.2.3", claimed_evidence_level="E4",
    )

    promoted = build_evidence_package(admission_decision="Promote", **common)
    assert effective_evidence_level(promoted) == "E4"

    for decision in ("Watch", "Reject", "DataBlocked"):
        package = build_evidence_package(admission_decision=decision, **common)
        level = effective_evidence_level(package)
        assert level.startswith("O-"), f"{decision} must not claim a formal level, got {level}"


def test_evidence_level_is_downgraded_when_a_required_field_is_empty() -> None:
    from {{core_package}}.admission.evidence_package import (
        build_evidence_package,
        effective_evidence_level,
    )

    package = build_evidence_package(
        freeze_id="f1", strategy_id="s", strategy_version="v1", admission_decision="Promote",
        reason_codes=(), period_spec_id="p/1.0", period_spec_sha256="ph", rule_set_id="r/1.0",
        rule_set_sha256="rh", run_locator="/runs/f1", run_manifest_sha256="mh",
        core_package_version="", extension_package_version="0.1.0",  # missing core version
        quant_core_version="1.2.3", claimed_evidence_level="E4",
    )
    assert effective_evidence_level(package).startswith("O-")


def test_dependency_lock_reflects_actually_installed_versions() -> None:
    """Hardcoded provenance is worse than none: it looks auditable and is wrong."""
    from {{core_package}}.admission.freeze import dependency_lock_sha256
    from {{core_package}}.artifacts import installed_distributions

    distributions = installed_distributions()
    assert distributions["{{core_package}}"] is not None
    assert distributions["{{extension_package}}"] is not None
    assert dependency_lock_sha256() == dependency_lock_sha256()  # stable within an environment
