from __future__ import annotations

import pandas as pd

from research.objective_06_etf_trend_defense.backtest import run_backtest
from research.objective_06_etf_trend_defense.data import prepare_data
from research.objective_06_etf_trend_defense.strategy import generate_targets
from research.testing.fixtures import make_fixture


def test_fixture_is_point_in_time_and_unique() -> None:
    prepared = prepare_data(make_fixture("06", 60))
    assert not prepared.duplicated(["trade_date", "instrument_id"]).any()
    assert (
        prepared["known_at"].dt.tz_convert("Asia/Shanghai").dt.date
        >= prepared["trade_date"].dt.date
    ).all()


def test_targets_are_complete_and_execute_next_session() -> None:
    prepared = prepare_data(make_fixture("06", 80))
    targets = generate_targets(prepared, window=10)
    sums = targets.groupby("decision_at")["target_weight"].sum()
    assert (sums.round(12) == 1.0).all()
    assert (targets["effective_from"] > targets["decision_at"]).all()


def test_zero_cost_equals_gross_return() -> None:
    prepared = prepare_data(make_fixture("06", 80))
    targets = generate_targets(prepared, window=10)
    result = run_backtest(
        prepared, targets, commission_bps=0.0, slippage_tiers=(), default_slippage_bps=0.0
    )
    pd.testing.assert_series_equal(result["gross_return"], result["net_return"], check_names=False)


def test_backtest_is_reproducible() -> None:
    prepared = prepare_data(make_fixture("06", 80))
    targets = generate_targets(prepared, window=10)
    first = run_backtest(prepared, targets)
    second = run_backtest(prepared, targets)
    pd.testing.assert_frame_equal(first, second)
