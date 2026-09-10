"""End-to-end admission chain: evaluate -> freeze/evidence persisted ->
ledger -> deferral declared/applied/expired -> replay from stored inputs.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from {{core_package}}.admission.judge import judge
from {{core_package}}.admission.ledger import (
    active_deferred_gates,
    append_decision,
    declare_deferral,
    expired_deferrals,
    read_ledger,
)
from {{core_package}}.admission.metrics import compute_metrics
from {{core_package}}.admission.period_spec import load_period_spec
from {{core_package}}.admission.rule_set import load_rule_set
from {{core_package}}.config import resolve
from {{core_package}}.data import build_bounded_view
from {{core_package}}.data.store import find_release_for
from {{core_package}}.discovery import discover_strategies, load_implementation
from {{core_package}}.workflows import data_refresh as data_refresh_workflow

CORE = "{{core_package}}"


def _assemble(tmp_path: Path):
    config, _, _ = resolve(profile_id="default")
    data_refresh_workflow.run(project_root=tmp_path, config=config)
    period_spec = load_period_spec("fixture_periods")
    rule_set = load_rule_set("fixture_rules")
    release = find_release_for(tmp_path, config.paths.data_root, period_spec.lockbox[1])
    view = build_bounded_view(release, period_spec.validation[0])
    info = discover_strategies(CORE)[("fixture_momentum", "v1")]
    implementation = load_implementation(info.descriptor)
    result = implementation.generate(view, params={"window": config.strategy.window, "top_k": config.strategy.top_k})
    weights = getattr(result, "weights", None) or {}
    metrics = compute_metrics(release.content, weights, validation=period_spec.validation, lockbox=period_spec.lockbox)
    return config, period_spec, rule_set, metrics


def test_evaluate_produces_a_ledger_row(tmp_path: Path) -> None:
    config, period_spec, rule_set, metrics = _assemble(tmp_path)
    result = judge(
        strategy_id="fixture_momentum", strategy_version="v1", engineering_status="PASS",
        data_status="PASS", rule_set=rule_set, metrics=metrics,
    )
    append_decision(
        project_root=tmp_path, admission_root=config.paths.admission_root, trade_date="2026-02-19",
        freeze_id="test_freeze", judgment=result,
    )
    rows = read_ledger(tmp_path, config.paths.admission_root)
    assert len(rows) == 1
    assert rows[0]["admission_decision"] == result.admission_decision


def test_decision_is_replayable_from_the_stored_metrics_board_alone(tmp_path: Path) -> None:
    """The judge never re-touches data/strategy code -- calling it twice
    with the same stored metrics reproduces byte-identical output."""
    _, _, rule_set, metrics = _assemble(tmp_path)
    first = judge(strategy_id="fixture_momentum", strategy_version="v1", engineering_status="PASS",
                  data_status="PASS", rule_set=rule_set, metrics=metrics)
    second = judge(strategy_id="fixture_momentum", strategy_version="v1", engineering_status="PASS",
                   data_status="PASS", rule_set=rule_set, metrics=metrics)
    assert first.admission_decision == second.admission_decision
    assert first.reason_codes == second.reason_codes


def test_declared_deferral_is_picked_up_by_the_next_evaluation(tmp_path: Path) -> None:
    config, period_spec, rule_set, metrics = _assemble(tmp_path)

    # force the scenario: whatever the real metric says, prove the deferral
    # mechanism itself by feeding a metric that would otherwise Reject.
    # Only validation_net_sharpe rejects here -- lockbox_net_sharpe and
    # max_drawdown are set to comfortably PASS, so the only gate under test
    # is the one deferral declared below is scoped to.
    forced_metrics = dict(metrics)
    forced_metrics["validation_net_sharpe"] = -5.0
    forced_metrics["lockbox_net_sharpe"] = 0.8
    forced_metrics["max_drawdown"] = -0.05

    without_deferral = judge(
        strategy_id="fixture_momentum", strategy_version="v1", engineering_status="PASS",
        data_status="PASS", rule_set=rule_set, metrics=forced_metrics,
    )
    assert without_deferral.admission_decision == "Reject"

    declare_deferral(
        project_root=tmp_path, admission_root=config.paths.admission_root, strategy_id="fixture_momentum",
        strategy_version="v1", gate_name="validation_net_sharpe", owner="research-owner",
        expires_at=(datetime.now(timezone.utc) + timedelta(days=30)).isoformat(),
        reason="known short sample, evidence pending",
    )
    active = active_deferred_gates(tmp_path, config.paths.admission_root, "fixture_momentum", "v1")
    assert "validation_net_sharpe" in active

    with_deferral = judge(
        strategy_id="fixture_momentum", strategy_version="v1", engineering_status="PASS",
        data_status="PASS", rule_set=rule_set, metrics=forced_metrics, active_deferrals=active,
    )
    assert with_deferral.admission_decision in {"Watch"}
    assert with_deferral.admission_decision != "Promote"


def test_expired_deferral_no_longer_applies(tmp_path: Path) -> None:
    config, _, rule_set, metrics = _assemble(tmp_path)
    declare_deferral(
        project_root=tmp_path, admission_root=config.paths.admission_root, strategy_id="fixture_momentum",
        strategy_version="v1", gate_name="validation_net_sharpe", owner="research-owner",
        expires_at=(datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),  # already expired
        reason="stale deferral",
    )
    active = active_deferred_gates(tmp_path, config.paths.admission_root, "fixture_momentum", "v1")
    assert "validation_net_sharpe" not in active
    expired = expired_deferrals(tmp_path, config.paths.admission_root)
    assert len(expired) == 1
