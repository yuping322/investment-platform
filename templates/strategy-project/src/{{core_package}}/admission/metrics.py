"""Fixture metrics board: a buy-and-hold-over-the-window backtest.

Simplified deliberately (single decision at the window start, no
rebalancing) to keep the template's fixture chain small -- a real project
replaces this with its actual walk-forward evaluation over the real
published `daily`/`paper` ledger (see `review.load_daily_ledger`), but the
interface (closes + weights + period -> a metrics dict consumed by a
data-only judge) is the real shape to keep.

Delegates the actual Sharpe/drawdown arithmetic to
`review.boards.performance_summary` rather than calling
`quant_core.evaluation.performance` a second time with its own defaults --
before this, `admission` computed Sharpe with quant-core's *arithmetic*
default while `review` boards used *geometric* (docs decision: geometric +
ddof=1 project-wide), so the same word "Sharpe" silently meant two
different numbers depending which command printed it. One metrics owner
now: `review.boards.METRICS_VERSION`.
"""

from __future__ import annotations

import pandas as pd

from ..review.boards import performance_summary

# `sharpe_ratio`'s own arithmetic-mode guard treats fewer than 2 points as
# an unusable ratio; this call site keeps that same floor explicitly
# (rather than review's much larger cross-run `MINIMUM_OBSERVATIONS`,
# which is not the right bar for a single validation/lockbox window in the
# tiny fixture period_spec) but reports it as `None` (insufficient), not a
# misleadingly precise 0.0 -- `rule_set.compare` already treats `None` as
# `INSUFFICIENT`.
_MINIMUM_WINDOW_OBSERVATIONS = 2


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
        summary = performance_summary(returns, minimum_observations=_MINIMUM_WINDOW_OBSERVATIONS)
        metrics[f"{label}_net_sharpe"] = summary["sharpe"]
    full_returns = portfolio_returns(closes, weights, validation[0], lockbox[1])
    metrics["max_drawdown"] = performance_summary(
        full_returns, minimum_observations=_MINIMUM_WINDOW_OBSERVATIONS
    )["max_drawdown"]
    return metrics
