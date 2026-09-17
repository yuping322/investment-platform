"""Minimal accounting: turnover, flat cost, mark-to-market daily return,
and cross-run position carry.

Position carry (docs §13, review-board-contract.md): each run reads the
most recent prior *published, COMPLETE* run's recorded target weights for
the same `(strategy_id, strategy_version)` and marks that carried position
to market against today's close. This replaces the earlier fixture
limitation where `prior_weights` was always empty and `realized_pnl` was
always 0.0 on every run -- the first run for a strategy still has no prior
position (nothing was held overnight yet), which is the correct answer,
not a limitation.

`net_return` is a *fraction of notional* (the same convention
`quant_core.evaluation.performance` expects), not a dollar P&L: this
fixture ledger never tracks absolute capital, only portfolio weights, so
day-over-day price moves on carried weights are the only return that can
be computed without inventing an account size.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from ..artifacts import RunStatus
from ..artifacts.run_store import iter_published_runs, load_manifest
from ..execution import FillRecord

COMMISSION_BPS = 5.0  # flat fixture cost model; calibrate per instrument/venue for real use


@dataclass(frozen=True)
class DailyPnL:
    trade_date: str
    turnover: float
    cost: float
    market_return: float
    realized_pnl: float
    net_return: float
    note: str


class AmbiguousPriorPositionError(ValueError):
    """Two published COMPLETE runs recorded the same strategy on the same
    prior trade_date with different target weights. Silently picking one
    would be exactly the disguised "latest" pointer `data/store.py`
    refuses for data releases -- refuse here too rather than guess.
    """


def compute_daily_pnl(
    *,
    trade_date: str,
    fills: tuple[FillRecord, ...],
    prior_weights: dict[str, float],
    prices_as_of: pd.Series,
    prior_prices: pd.Series | None,
) -> DailyPnL:
    turnover = sum(abs(fill.weight_after - fill.weight_before) for fill in fills)
    cost = turnover * COMMISSION_BPS / 10_000.0
    market_return = 0.0
    if prior_weights and prior_prices is not None:
        for symbol, weight in prior_weights.items():
            if weight == 0.0:
                continue
            prior_price = float(prior_prices.get(symbol, float("nan")))
            current_price = float(prices_as_of.get(symbol, float("nan")))
            # NaN (symbol missing from either row) or a zero/garbage prior
            # price cannot support a return -- skip that symbol's
            # contribution rather than propagate a NaN/inf into the whole
            # day's return.
            if prior_price != prior_price or current_price != current_price or prior_price == 0.0:
                continue
            market_return += weight * (current_price / prior_price - 1.0)
    net_return = market_return - cost
    return DailyPnL(
        trade_date=trade_date,
        turnover=turnover,
        cost=cost,
        market_return=market_return,
        # fixture accounting: no open-lot ledger, so mark-to-market *is*
        # the realized figure -- there is no separate unrealized carry to
        # subtract out.
        realized_pnl=market_return,
        net_return=net_return,
        note="mark-to-market return on positions carried from the prior published run, minus flat cost",
    )


def load_prior_position(
    project_root: Path,
    runs_root: str,
    *,
    strategy_id: str,
    strategy_version: str,
    before_trade_date: str,
) -> dict[str, float]:
    """Return the most recent published COMPLETE run's recorded target
    weights for one strategy, strictly before `before_trade_date`.

    Empty when no such run exists (this strategy's first day) or the
    strategy was not READY in every candidate run. Read-only: only reads
    manifests `daily`/`paper` already published; never recomputes a
    strategy's signal or re-touches price data.
    """
    key = f"{strategy_id}@{strategy_version}"
    best_date: str | None = None
    best_weights: dict[str, float] = {}
    for run_dir in iter_published_runs(project_root, runs_root):
        manifest = load_manifest(run_dir)
        if manifest.get("status") != RunStatus.COMPLETE.value:
            continue
        candidate_date = manifest.get("trade_date")
        if candidate_date is None or candidate_date >= before_trade_date:
            continue
        if manifest.get("strategy_local_status", {}).get(key) != "READY":
            continue
        weights = (manifest.get("target_weights") or {}).get(key)
        if not weights:
            continue
        if best_date is not None and candidate_date == best_date and weights != best_weights:
            raise AmbiguousPriorPositionError(
                f"{key}: two published runs both claim trade_date={candidate_date} "
                f"with different target weights"
            )
        if best_date is None or candidate_date > best_date:
            best_date, best_weights = candidate_date, dict(weights)
    return best_weights


__all__ = [
    "AmbiguousPriorPositionError",
    "COMMISSION_BPS",
    "DailyPnL",
    "compute_daily_pnl",
    "load_prior_position",
]
