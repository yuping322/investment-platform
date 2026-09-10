"""Deterministic fixture close-price source.

Clearly a fixture: made-up symbols, made-up drift, no real market data, no
network, no credentials. A real project replaces this with a real provider
adapter -- it should not be extended in place.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from {{core_package}}.contracts.data_source import ProviderResult

FIXTURE_SYMBOLS: tuple[str, ...] = ("FXA", "FXB", "FXC", "FXD")
FIXTURE_SOURCE_ID = "fixture_prices"
FIXTURE_SOURCE_VERSION = "v1"


def fixture_trading_days(start: str = "2026-01-02", periods: int = 40) -> pd.DatetimeIndex:
    return pd.bdate_range(start=start, periods=periods)


def fixture_close_prices() -> pd.DataFrame:
    """Deterministic (seeded) synthetic close prices for FIXTURE_SYMBOLS.

    Each symbol gets a different fixed drift so cross-sectional momentum has
    something real to differentiate -- this is what lets the fixture
    strategy and its tests be meaningful rather than trivially flat.
    """
    days = fixture_trading_days()
    columns: dict[str, np.ndarray] = {}
    for index, symbol in enumerate(FIXTURE_SYMBOLS):
        rng = np.random.default_rng(seed=1000 + index)
        drift = 0.0006 * index - 0.0009
        steps = rng.normal(loc=drift, scale=0.01, size=len(days))
        columns[symbol] = 100.0 * np.cumprod(1.0 + steps)
    frame = pd.DataFrame(columns, index=days)
    frame.index.name = "trade_date"
    return frame


def provide() -> ProviderResult:
    """The injected factory: returns a fully-identified provider result.

    Referenced by a "module:callable" string from the business profile
    (resources/profiles/default.yaml), never imported directly by core.
    """
    return ProviderResult(
        source_id=FIXTURE_SOURCE_ID,
        source_version=FIXTURE_SOURCE_VERSION,
        content=fixture_close_prices(),
    )
