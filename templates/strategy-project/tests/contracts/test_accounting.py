from __future__ import annotations

import pandas as pd

from {{core_package}}.accounting import compute_daily_pnl
from {{core_package}}.execution import FillRecord


def test_no_prior_position_has_zero_market_return() -> None:
    """The first day a position exists, nothing was held overnight -- a
    zero market return is the correct answer, not a limitation."""
    fills = (FillRecord(symbol="FXA", trade_date="2026-01-02", weight_before=0.0, weight_after=0.5, price=100.0),)
    pnl = compute_daily_pnl(
        trade_date="2026-01-02", fills=fills, prior_weights={},
        prices_as_of=pd.Series({"FXA": 100.0}), prior_prices=None,
    )
    assert pnl.market_return == 0.0
    assert pnl.turnover == 0.5
    assert pnl.cost > 0.0
    assert pnl.net_return == -pnl.cost


def test_carried_position_marks_to_market() -> None:
    """A position held unchanged (no fills) must still earn/lose the
    day's price move on its carried weight."""
    pnl = compute_daily_pnl(
        trade_date="2026-01-03", fills=(), prior_weights={"FXA": 0.5},
        prices_as_of=pd.Series({"FXA": 110.0}), prior_prices=pd.Series({"FXA": 100.0}),
    )
    assert pnl.turnover == 0.0
    assert pnl.cost == 0.0
    assert pnl.market_return == 0.5 * (110.0 / 100.0 - 1.0)
    assert pnl.net_return == pnl.market_return
    assert pnl.realized_pnl == pnl.market_return


def test_market_return_and_cost_both_apply_on_a_rebalance_day() -> None:
    fills = (
        FillRecord(symbol="FXA", trade_date="2026-01-04", weight_before=0.5, weight_after=0.2, price=110.0),
        FillRecord(symbol="FXB", trade_date="2026-01-04", weight_before=0.0, weight_after=0.3, price=50.0),
    )
    pnl = compute_daily_pnl(
        trade_date="2026-01-04", fills=fills, prior_weights={"FXA": 0.5},
        prices_as_of=pd.Series({"FXA": 121.0, "FXB": 50.0}), prior_prices=pd.Series({"FXA": 110.0, "FXB": 50.0}),
    )
    expected_market_return = 0.5 * (121.0 / 110.0 - 1.0)
    assert pnl.market_return == expected_market_return
    assert pnl.turnover == 0.3 + 0.3  # |0.2-0.5| + |0.3-0.0|
    assert pnl.net_return == expected_market_return - pnl.cost


def test_missing_prior_price_skips_that_symbols_contribution_without_crashing() -> None:
    """A symbol present in the carried weights but absent from either
    day's price row (e.g. delisted) must not turn the whole day's return
    into NaN."""
    pnl = compute_daily_pnl(
        trade_date="2026-01-05", fills=(), prior_weights={"FXA": 0.3, "FXZ": 0.2},
        prices_as_of=pd.Series({"FXA": 105.0}),  # FXZ absent today
        prior_prices=pd.Series({"FXA": 100.0, "FXZ": 40.0}),
    )
    assert pnl.market_return == 0.3 * (105.0 / 100.0 - 1.0)
    assert pnl.market_return == pnl.market_return  # not NaN


def test_zero_weight_prior_position_contributes_nothing() -> None:
    pnl = compute_daily_pnl(
        trade_date="2026-01-06", fills=(), prior_weights={"FXA": 0.0},
        prices_as_of=pd.Series({"FXA": 200.0}), prior_prices=pd.Series({"FXA": 100.0}),
    )
    assert pnl.market_return == 0.0
