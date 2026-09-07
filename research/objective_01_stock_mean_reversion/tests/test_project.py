from __future__ import annotations

import pandas as pd

from research.objective_01_stock_mean_reversion.backtest import run_backtest
from research.objective_01_stock_mean_reversion.data import make_fixture, prepare_data
from research.objective_01_stock_mean_reversion.strategy import generate_targets


def test_targets_are_next_session_and_sum_to_one() -> None:
    data = prepare_data(make_fixture(70))
    targets = generate_targets(data, window=8)
    assert (targets["effective_from"] > targets["decision_at"]).all()
    assert (targets.groupby("decision_at")["target_weight"].sum().round(10) == 1).all()


def test_zero_cost_is_gross() -> None:
    data = prepare_data(make_fixture(70))
    targets = generate_targets(data, window=8)
    result = run_backtest(data, targets, cost_bps=0)
    pd.testing.assert_series_equal(result["gross_return"], result["net_return"], check_names=False)

