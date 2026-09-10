import pandas as pd
import pytest

from research.objective_12_option_volatility.project import (
    generate_targets,
    prepare_data,
    run_backtest,
)
from research.testing.fixtures import make_fixture


def test_option_risk_fields_and_quotes_are_valid() -> None:
    data = prepare_data(make_fixture("12", 50))
    assert data["close"].gt(0).all()
    assert data[["delta", "gamma", "vega", "volume"]].notna().all().all()


def test_option_target_is_limited() -> None:
    data = prepare_data(make_fixture("12", 80))
    targets = generate_targets(data)
    assert targets.loc[targets["instrument_id"] == "OPT.TEST", "target_weight"].abs().max() <= 0.25
    assert (targets.groupby("decision_at")["target_weight"].sum() == 1).all()


def test_backtest_fails_closed_without_historical_bid_ask() -> None:
    data = prepare_data(make_fixture("12", 80))
    targets = generate_targets(data, threshold=-1.0)
    first_trade_date = targets.loc[
        targets["target_weight"].gt(0) & targets["instrument_id"].ne("CASH.CNY"),
        "effective_from",
    ].iloc[0]
    data.loc[data["trade_date"].eq(first_trade_date), ["bid", "ask"]] = float("nan")

    with pytest.raises(ValueError, match="historical bid/ask unavailable"):
        run_backtest(data, targets)


def test_after_hours_quote_cannot_be_marked_executable() -> None:
    raw = make_fixture("12", 50)
    raw["quote_observed_at"] = raw["trade_date"].dt.tz_localize("Asia/Shanghai") + pd.Timedelta(
        hours=22
    )

    with pytest.raises(ValueError, match="during its trade session"):
        prepare_data(raw)
