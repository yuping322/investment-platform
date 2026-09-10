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
