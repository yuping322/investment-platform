"""Admission judge: fail-closed aggregation, deferral rules, replayability.

docs strategy-admission-framework.md §16.1.
"""

from __future__ import annotations

import pytest

from {{core_package}}.admission.judge import NonDeferrableGateError, judge
from {{core_package}}.admission.rule_set import RuleSet

RULE_SET = RuleSet(
    rule_set_id="test_rules/1.0", metrics_version="test_metrics/1.0",
    gates={
        "validation_net_sharpe": {
            "promote": 0.6, "reject": 0.0, "higher_is_better": True,
            "reject_reason": "return_gate_failed", "defer_reason": "return_gate_deferred",
        },
        "max_drawdown": {
            "promote": -0.20, "reject": -0.40, "higher_is_better": True,
            "reject_reason": "risk_drawdown_exceeded",
        },
    },
    sha256="test-hash", raw={},
)


def test_all_pass_yields_promote() -> None:
    result = judge(
        strategy_id="s", strategy_version="v1", engineering_status="PASS", data_status="PASS",
        rule_set=RULE_SET, metrics={"validation_net_sharpe": 0.8, "max_drawdown": -0.10},
    )
    assert result.admission_decision == "Promote"
    assert "minimum_gates_passed" in result.reason_codes


def test_middle_band_yields_watch_not_binary() -> None:
    result = judge(
        strategy_id="s", strategy_version="v1", engineering_status="PASS", data_status="PASS",
        rule_set=RULE_SET, metrics={"validation_net_sharpe": 0.3, "max_drawdown": -0.10},
    )
    assert result.admission_decision == "Watch"


def test_reject_below_threshold() -> None:
    result = judge(
        strategy_id="s", strategy_version="v1", engineering_status="PASS", data_status="PASS",
        rule_set=RULE_SET, metrics={"validation_net_sharpe": -0.5, "max_drawdown": -0.10},
    )
    assert result.admission_decision == "Reject"
    assert "return_gate_failed" in result.reason_codes


def test_engineering_failed_short_circuits_to_data_blocked_even_with_good_metrics() -> None:
    """Hard errors are never overridden by good economic evidence."""
    result = judge(
        strategy_id="s", strategy_version="v1", engineering_status="FAILED", data_status="PASS",
        rule_set=RULE_SET, metrics={"validation_net_sharpe": 5.0, "max_drawdown": 0.0},
    )
    assert result.admission_decision == "DataBlocked"


def test_data_block_short_circuits_even_with_good_metrics() -> None:
    result = judge(
        strategy_id="s", strategy_version="v1", engineering_status="PASS", data_status="BLOCK",
        rule_set=RULE_SET, metrics={"validation_net_sharpe": 5.0, "max_drawdown": 0.0},
    )
    assert result.admission_decision == "DataBlocked"


def test_missing_metric_is_blocked_not_skipped() -> None:
    result = judge(
        strategy_id="s", strategy_version="v1", engineering_status="PASS", data_status="PASS",
        rule_set=RULE_SET, metrics={"validation_net_sharpe": 0.8},  # max_drawdown missing
    )
    assert result.admission_decision == "DataBlocked"


def test_deferred_return_gate_downgrades_reject_to_watch_never_promote() -> None:
    result = judge(
        strategy_id="s", strategy_version="v1", engineering_status="PASS", data_status="PASS",
        rule_set=RULE_SET, metrics={"validation_net_sharpe": -0.5, "max_drawdown": -0.10},
        active_deferrals=frozenset({"validation_net_sharpe"}),
    )
    assert result.admission_decision == "Watch"
    assert "return_gate_deferred" in result.reason_codes
    assert result.admission_decision != "Promote"


def test_risk_gate_is_never_deferrable_even_if_named_in_active_deferrals() -> None:
    """max_drawdown has no defer_reason (risk is not in the deferrable
    domain allowlist); deferring it must fail loudly, not silently no-op."""
    with pytest.raises(NonDeferrableGateError):
        judge(
            strategy_id="s", strategy_version="v1", engineering_status="PASS", data_status="PASS",
            rule_set=RULE_SET, metrics={"validation_net_sharpe": 0.8, "max_drawdown": -0.50},
            active_deferrals=frozenset({"max_drawdown"}),
        )


def test_judgment_is_replayable_from_metrics_alone() -> None:
    """The judge is data-only: same rule_set + same metrics -> same
    decision, with no other inputs (no data access, no strategy call)."""
    metrics = {"validation_net_sharpe": 0.3, "max_drawdown": -0.25}
    first = judge(strategy_id="s", strategy_version="v1", engineering_status="PASS",
                  data_status="PASS", rule_set=RULE_SET, metrics=metrics)
    second = judge(strategy_id="s", strategy_version="v1", engineering_status="PASS",
                   data_status="PASS", rule_set=RULE_SET, metrics=metrics)
    assert first == second
