"""Cross-project correctness checks for the research contract."""

from __future__ import annotations

import importlib
from typing import Any

import numpy as np
import pandas as pd

from research.testing.fixtures import make_fixture

PROJECTS: list[tuple[str, str, str, str, dict[str, Any]]] = [
    (
        "01",
        "research.objective_01_stock_mean_reversion.data",
        "research.objective_01_stock_mean_reversion.strategy",
        "research.objective_01_stock_mean_reversion.backtest",
        {"cost_bps": 0.0},
    ),
    (
        "02",
        "research.objective_02_index_futures_basis.project",
        "research.objective_02_index_futures_basis.project",
        "research.objective_02_index_futures_basis.project",
        {"cost_bps": 0.0},
    ),
    (
        "03",
        "research.objective_03_convertible_bond_convexity.project",
        "research.objective_03_convertible_bond_convexity.project",
        "research.objective_03_convertible_bond_convexity.project",
        {"cost_bps": 0.0},
    ),
    (
        "04",
        "research.objective_04_quality_shareholder_return.data",
        "research.objective_04_quality_shareholder_return.strategy",
        "research.objective_04_quality_shareholder_return.backtest",
        {"cost_bps": 0.0},
    ),
    (
        "05",
        "research.objective_05_cross_asset_trend.project",
        "research.objective_05_cross_asset_trend.project",
        "research.objective_05_cross_asset_trend.project",
        {"cost_bps": 0.0},
    ),
    (
        "06",
        "research.objective_06_etf_trend_defense.data",
        "research.objective_06_etf_trend_defense.strategy",
        "research.objective_06_etf_trend_defense.backtest",
        {"commission_bps": 0.0, "slippage_tiers": (), "default_slippage_bps": 0.0},
    ),
    (
        "07",
        "research.objective_07_industry_regime.project",
        "research.objective_07_industry_regime.project",
        "research.objective_07_industry_regime.project",
        {"cost_bps": 0.0},
    ),
    (
        "08",
        "research.objective_08_fund_discount.project",
        "research.objective_08_fund_discount.project",
        "research.objective_08_fund_discount.project",
        {"cost_bps": 0.0},
    ),
    (
        "09",
        "research.objective_09_intraday_seasonality.project",
        "research.objective_09_intraday_seasonality.project",
        "research.objective_09_intraday_seasonality.project",
        {"cost_bps": 0.0},
    ),
    (
        "10",
        "research.objective_10_information_diffusion.data",
        "research.objective_10_information_diffusion.strategy",
        "research.objective_10_information_diffusion.backtest",
        {"cost_bps": 0.0},
    ),
    (
        "11",
        "research.objective_11_ah_relative_value.project",
        "research.objective_11_ah_relative_value.project",
        "research.objective_11_ah_relative_value.project",
        {"a_cost_bps": 0.0, "h_cost_bps": 0.0, "include_fx_spread": False},
    ),
    (
        "12",
        "research.objective_12_option_volatility.project",
        "research.objective_12_option_volatility.project",
        "research.objective_12_option_volatility.project",
        {"quote_cost_scale": 0.0},
    ),
]


def _expect_bad_visibility(label: str, data_module: Any) -> None:
    raw = make_fixture(label, 60).copy()
    if "known_at" in raw:
        bad_day = pd.Timestamp(raw.loc[0, "trade_date"]).tz_localize("Asia/Shanghai")
        raw.loc[0, "known_at"] = bad_day - pd.Timedelta(days=3)
        try:
            data_module.prepare_data(raw)
        except ValueError:
            return
        raise AssertionError("prepare_data accepted known_at before trade_date")
    if "nav_known_at" in raw:
        bad_day = pd.Timestamp(raw.loc[0, "trade_date"]).tz_localize("Asia/Shanghai")
        raw.loc[0, "nav_known_at"] = bad_day + pd.Timedelta(days=1)
        try:
            data_module.prepare_data(raw)
        except ValueError:
            return
        raise AssertionError("prepare_data accepted NAV after trade_date")


def main() -> int:
    for label, data_name, strategy_name, backtest_name, zero_cost in PROJECTS:
        data_module = importlib.import_module(data_name)
        strategy_module = importlib.import_module(strategy_name)
        backtest_module = importlib.import_module(backtest_name)
        prepared = data_module.prepare_data(make_fixture(label, 60))
        _expect_bad_visibility(label, data_module)
        targets = strategy_module.generate_targets(prepared)
        if targets.duplicated(["decision_at", "instrument_id"]).any():
            raise AssertionError(f"{label}: duplicate target keys")
        sums = targets.groupby("decision_at")["target_weight"].sum()
        if not np.allclose(sums.to_numpy(), 1.0):
            raise AssertionError(f"{label}: incomplete target weights")
        if not (targets["effective_from"] > targets["decision_at"]).all():
            raise AssertionError(f"{label}: target becomes effective before decision")
        result = backtest_module.run_backtest(prepared, targets, **zero_cost)
        required = {"gross_return", "cost", "net_return", "nav"}
        if not required.issubset(result.columns):
            raise AssertionError(f"{label}: incomplete backtest result")
        if not np.isfinite(result[list(required)].to_numpy()).all():
            raise AssertionError(f"{label}: non-finite result")
        if not np.allclose(result["gross_return"], result["net_return"]):
            raise AssertionError(f"{label}: zero-cost result differs from gross result")
        print(f"{label}: invariants passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
