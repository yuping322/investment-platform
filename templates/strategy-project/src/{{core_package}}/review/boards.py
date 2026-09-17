"""Review boards: the project's one performance-metrics entry point, plus
the period/yearly/single-strategy boards built from it.

`METRICS_VERSION` is this project's numeric-convention identity (docs
strategy-admission-framework.md §8.1: "指标口径变化改 metrics_version").
Every function here delegates the actual arithmetic to
`quant_core.evaluation.performance` -- this module owns *which* method and
*which* ddof are used project-wide, not the formulas themselves. Changing
either is a convention change and must bump `METRICS_VERSION`.

Convention fixed here: **geometric** annualization (`annualized_return`/
`sharpe_ratio` with ``method="geometric"``) and **ddof=1** for volatility.
Geometric is chosen because it shares its return definition with
`calmar_ratio` and `max_drawdown`'s NAV path, so a period's Sharpe, Calmar
and drawdown are computed over the *same* compounded wealth curve rather
than two different return conventions quietly disagreeing with each other.
"""

from __future__ import annotations

from typing import Any

import pandas as pd
from quant_core.evaluation.performance import (
    annualized_return,
    annualized_volatility,
    calmar_ratio,
    cumulative_nav,
    max_drawdown,
    sharpe_ratio,
    sortino_ratio,
    win_rate,
)

from .status import board_status

METRICS_VERSION = "{{project_id}}_review_metrics/1.0"

PERIODS_PER_YEAR = 252.0
MINIMUM_OBSERVATIONS = 20  # below this, every ratio is None rather than a misleadingly precise number

_NONE_SUMMARY: dict[str, Any] = {
    "total_return": None, "annual_return": None, "annual_volatility": None,
    "sharpe": None, "sortino": None, "calmar": None, "max_drawdown": None, "win_rate": None,
}


def performance_summary(
    returns: pd.Series, *, periods_per_year: float = PERIODS_PER_YEAR,
    minimum_observations: int = MINIMUM_OBSERVATIONS,
) -> dict[str, Any]:
    """The project's single performance-metrics entry point.

    Returns ``None`` for every ratio below `minimum_observations` --
    returning 0.0 instead would be indistinguishable from "computed and
    genuinely flat", and a RuleSet gate comparing a `None` against a
    threshold must read it as `INSUFFICIENT`, not as a real zero.
    """
    valid = pd.to_numeric(returns, errors="coerce").dropna()
    n = int(len(valid))
    if n < minimum_observations:
        return {
            "n_observations": n, "metrics_version": METRICS_VERSION,
            "evidence_status": board_status(n, minimum=minimum_observations),
            **_NONE_SUMMARY,
        }
    nav = cumulative_nav(valid)
    return {
        "n_observations": n,
        "metrics_version": METRICS_VERSION,
        "evidence_status": "ok",
        "total_return": float(nav.iloc[-1] - 1.0),
        "annual_return": float(
            annualized_return(valid, periods_per_year=periods_per_year, method="geometric")
        ),
        "annual_volatility": float(
            annualized_volatility(valid, periods_per_year=periods_per_year, ddof=1)
        ),
        "sharpe": float(sharpe_ratio(valid, periods_per_year=periods_per_year, method="geometric")),
        "sortino": float(sortino_ratio(valid, periods_per_year=periods_per_year)),
        "calmar": float(calmar_ratio(valid, periods_per_year=periods_per_year)),
        "max_drawdown": float(max_drawdown(valid, method="geometric")),
        "win_rate": float(win_rate(valid)),
    }


def label_period(trade_date: str, period_spec) -> str | None:
    """Assign one trade_date to exactly one of research/validation/lockbox/
    forward, honoring `period_spec.boundary_convention` when two adjacent
    ranges both claim the same date (docs §7 rule 1: boundary ownership
    must be explicit, never a code default).
    """
    ts = pd.Timestamp(trade_date)
    ranges = {
        "research": period_spec.research, "validation": period_spec.validation,
        "lockbox": period_spec.lockbox,
    }
    matches = [
        name for name, (start, end) in ranges.items()
        if pd.Timestamp(start) <= ts <= pd.Timestamp(end)
    ]
    if ts >= pd.Timestamp(period_spec.forward_start):
        matches.append("forward")
    if len(matches) <= 1:
        return matches[0] if matches else None
    owner = period_spec.boundary_convention.removesuffix("_owns_shared_session")
    if owner not in matches:
        raise ValueError(
            f"{trade_date} matches {matches} but boundary_convention="
            f"{period_spec.boundary_convention!r} does not name any of them"
        )
    return owner


def single_strategy_board(ledger: pd.DataFrame) -> pd.DataFrame:
    """One row per (strategy_id, strategy_version): full-history summary."""
    if ledger.empty:
        return pd.DataFrame()
    rows = []
    for (strategy_id, strategy_version), group in ledger.groupby(
        ["strategy_id", "strategy_version"], sort=True
    ):
        returns = group.sort_values("trade_date").set_index("trade_date")["net_return"]
        rows.append({
            "strategy_id": strategy_id, "strategy_version": strategy_version,
            "date_min": group["trade_date"].min(), "date_max": group["trade_date"].max(),
            **performance_summary(returns),
        })
    return pd.DataFrame(rows)


_PERIOD_LABELS: tuple[str, ...] = ("research", "validation", "lockbox", "forward")


def period_board(ledger: pd.DataFrame, period_spec) -> pd.DataFrame:
    """One row per (strategy_id, strategy_version, period_label).

    Always emits all four canonical labels for every strategy in the
    ledger, even when a period has zero matching observations -- a period
    with no evidence yet must show up as an explicit `data_missing` row,
    not disappear from the board. Silently omitting it is exactly the
    "missing evidence defaults to a pass" failure docs
    strategy-admission-framework.md §5.2 calls out: a decision layer that
    only ever sees rows which exist has no way to distinguish "period not
    reached yet" from "period reached and fine".
    """
    if ledger.empty:
        return pd.DataFrame()
    frame = ledger.copy()
    frame["period_label"] = frame["trade_date"].map(lambda date: label_period(date, period_spec))
    rows = []
    for (strategy_id, strategy_version), group in frame.groupby(
        ["strategy_id", "strategy_version"], sort=True
    ):
        for label in _PERIOD_LABELS:
            part = group[group["period_label"].eq(label)].sort_values("trade_date")
            returns = part.set_index("trade_date")["net_return"]
            rows.append({
                "strategy_id": strategy_id, "strategy_version": strategy_version,
                "period_label": label, "period_spec_id": period_spec.spec_id,
                **performance_summary(returns),
            })
    return pd.DataFrame(rows)


def yearly_board(ledger: pd.DataFrame) -> pd.DataFrame:
    """One row per (strategy_id, strategy_version, year)."""
    if ledger.empty:
        return pd.DataFrame()
    frame = ledger.copy()
    frame["year"] = pd.to_datetime(frame["trade_date"]).dt.year
    rows = []
    for (strategy_id, strategy_version, year), group in frame.groupby(
        ["strategy_id", "strategy_version", "year"], sort=True
    ):
        returns = group.sort_values("trade_date").set_index("trade_date")["net_return"]
        rows.append({
            "strategy_id": strategy_id, "strategy_version": strategy_version,
            "year": int(year), **performance_summary(returns),
        })
    return pd.DataFrame(rows)


__all__ = [
    "METRICS_VERSION",
    "MINIMUM_OBSERVATIONS",
    "PERIODS_PER_YEAR",
    "label_period",
    "performance_summary",
    "period_board",
    "single_strategy_board",
    "yearly_board",
]
