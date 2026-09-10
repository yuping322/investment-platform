"""Run all twelve deterministic research fixtures in the documented order."""

from __future__ import annotations

import importlib
import sys

PROJECTS = [
    "research.objective_06_etf_trend_defense.run",
    "research.objective_01_stock_mean_reversion.run",
    "research.objective_04_quality_shareholder_return.run",
    "research.objective_10_information_diffusion.run",
    "research.objective_03_convertible_bond_convexity.run",
    "research.objective_07_industry_regime.run",
    "research.objective_05_cross_asset_trend.run",
    "research.objective_02_index_futures_basis.run",
    "research.objective_09_intraday_seasonality.run",
    "research.objective_08_fund_discount.run",
    "research.objective_11_ah_relative_value.run",
    "research.objective_12_option_volatility.run",
]


def main() -> int:
    for module_name in PROJECTS:
        print(f"\n=== {module_name} ===")
        previous_argv = sys.argv
        sys.argv = [module_name, "--fixture"]
        try:
            importlib.import_module(module_name).main()
        finally:
            sys.argv = previous_argv
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
