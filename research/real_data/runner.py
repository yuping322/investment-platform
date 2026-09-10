"""Bridge from objective run.py entry points to real data adapters."""

from __future__ import annotations

import argparse
import importlib
from collections.abc import Callable
from typing import Any

import pandas as pd

from . import akshare_backend as real
from .quality import describe_real_data, validate_real_data

REAL_RANGES: dict[str, tuple[str, str]] = {
    "01": ("20240101", "20240331"),
    "02": ("20240101", "20240331"),
    "03": ("20240101", "20240331"),
    "04": ("20240101", "20240331"),
    "05": ("20240101", "20240331"),
    "06": ("20240101", "20240331"),
    "07": ("20240101", "20240331"),
    "08": ("20240101", "20240331"),
    "09": ("20260901", "20260908"),
    "10": ("20260901", "20260908"),
    "11": ("20250101", "20250930"),
    "12": ("20260907", "20260908"),
}

ADAPTERS: dict[str, Callable[[str, str], pd.DataFrame]] = {
    "01": real.stock_mean_reversion,
    "02": real.index_futures_basis,
    "03": real.convertible_bond,
    "04": real.quality_shareholder_return,
    "05": real.cross_asset_trend,
    "06": real.etf_trend_defense,
    "07": real.industry_regime,
    "08": real.fund_discount,
    "10": real.information_diffusion,
    "11": real.ah_relative_value,
}

PREPARE_MODULES = {
    "01": "research.objective_01_stock_mean_reversion.data",
    "02": "research.objective_02_index_futures_basis.project",
    "03": "research.objective_03_convertible_bond_convexity.project",
    "04": "research.objective_04_quality_shareholder_return.data",
    "05": "research.objective_05_cross_asset_trend.project",
    "06": "research.objective_06_etf_trend_defense.data",
    "07": "research.objective_07_industry_regime.project",
    "08": "research.objective_08_fund_discount.project",
    "09": "research.objective_09_intraday_seasonality.project",
    "10": "research.objective_10_information_diffusion.data",
    "11": "research.objective_11_ah_relative_value.project",
    "12": "research.objective_12_option_volatility.project",
}


def load_objective_data(
    label: str,
    start: str | None = None,
    end: str | None = None,
    *,
    refresh: bool = False,
    cache_ttl_hours: float = 24.0,
) -> pd.DataFrame:
    """Fetch and prepare real data for one objective using its project contract."""
    default_start, default_end = REAL_RANGES[label]
    start = start or default_start
    end = end or default_end
    with real.cache_settings(refresh=refresh, ttl_hours=cache_ttl_hours):
        if label == "09":
            raw = real.intraday_seasonality(start, end)
        elif label == "12":
            raw = real.option_volatility(start, end)
        else:
            raw = ADAPTERS[label](start, end)
    lineage = raw.attrs.get("real_data")
    module = importlib.import_module(PREPARE_MODULES[label])
    prepared = module.prepare_data(raw)
    if lineage is not None:
        prepared.attrs["real_data"] = lineage
    validate_real_data(prepared, label)
    return prepared


def add_data_evidence(output: dict[str, Any], data: pd.DataFrame, *, fixture: bool) -> None:
    output["data_mode"] = "fixture" if fixture else "real"
    if not fixture:
        output["data_evidence"] = describe_real_data(data)


def parse_objective_args(label: str) -> argparse.Namespace:
    """Parse the common objective entry-point flags.

    Real data is the default.  ``--fixture`` is intentionally explicit so CI
    and deterministic unit smoke runs cannot be mistaken for market evidence.
    """
    default_start, default_end = REAL_RANGES[label]
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", action="store_true", help="use deterministic test data")
    parser.add_argument("--start", default=default_start)
    parser.add_argument("--end", default=default_end)
    parser.add_argument("--refresh", action="store_true", help="ignore cache and fetch again")
    parser.add_argument(
        "--cache-ttl-hours",
        type=float,
        default=24.0,
        help="maximum cache age in hours (0 always refreshes)",
    )
    return parser.parse_args()
