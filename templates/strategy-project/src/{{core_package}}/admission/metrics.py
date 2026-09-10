"""Fixture metrics board: a buy-and-hold-over-the-window backtest.

Simplified deliberately (single decision at the window start, no
rebalancing) to keep the template's fixture chain small -- a real project
replaces this with its actual walk-forward evaluation, but the interface
(closes + weights + period -> a metrics dict consumed by a data-only judge)
is the real shape to keep. Reuses quant-core's performance functions rather
than reimplementing Sharpe/drawdown locally.
"""

from __future__ import annotations

import pandas as pd
from quant_core.evaluation.performance import max_drawdown, sharpe_ratio


def portfolio_returns(closes: pd.DataFrame, weights: dict[str, float], start: str, end: str) -> pd.Series:
    window = closes.loc[start:end]
    period_returns = window.pct_change().dropna(how="all")
    weighted = sum(
        period_returns[symbol] * weight
        for symbol, weight in weights.items()
        if symbol in period_returns.columns
    )
    if isinstance(weighted, int):  # no matching symbols -> sum() returned 0
        return pd.Series(dtype=float)
    return weighted.dropna()


def compute_metrics(
    closes: pd.DataFrame, weights: dict[str, float], *,
    validation: tuple[str, str], lockbox: tuple[str, str],
) -> dict[str, float | None]:
    metrics: dict[str, float | None] = {}
    for label, (start, end) in (("validation", validation), ("lockbox", lockbox)):
        returns = portfolio_returns(closes, weights, start, end)
        metrics[f"{label}_net_sharpe"] = (
            float(sharpe_ratio(returns, periods_per_year=252.0)) if not returns.empty else None
        )
    full_returns = portfolio_returns(closes, weights, validation[0], lockbox[1])
    metrics["max_drawdown"] = float(max_drawdown(full_returns)) if not full_returns.empty else None
    return metrics
