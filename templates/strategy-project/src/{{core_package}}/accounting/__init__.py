"""Minimal accounting: turnover, flat cost, DailyPnL.

Known fixture limitation (documented, not hidden): this template does not
carry positions across runs, so `realized_pnl` on the run that establishes
a position is always 0.0 -- there is no prior-day position for today's
price move to act on. A real project's ledger must persist positions
between runs so DailyPnL reflects an actual forward return, not just the
cost of the trade that created the position. See docs/operations/
CURRENT_STATE.md.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..execution import FillRecord

COMMISSION_BPS = 5.0  # flat fixture cost model; calibrate per instrument/venue for real use


@dataclass(frozen=True)
class DailyPnL:
    trade_date: str
    turnover: float
    cost: float
    realized_pnl: float
    net_pnl: float
    note: str


def compute_daily_pnl(
    *, trade_date: str, fills: tuple[FillRecord, ...], realized_pnl: float = 0.0
) -> DailyPnL:
    turnover = sum(abs(fill.weight_after - fill.weight_before) for fill in fills)
    cost = turnover * COMMISSION_BPS / 10_000.0
    return DailyPnL(
        trade_date=trade_date,
        turnover=turnover,
        cost=cost,
        realized_pnl=realized_pnl,
        net_pnl=realized_pnl - cost,
        note=(
            "fixture accounting: positions are not carried across runs; "
            "realized_pnl is 0.0 on the run that establishes a position"
        ),
    )
