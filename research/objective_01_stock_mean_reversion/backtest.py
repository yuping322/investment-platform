from __future__ import annotations

import pandas as pd
from quant_core.evaluation.performance import cumulative_nav


def run_backtest(
    prepared: pd.DataFrame, targets: pd.DataFrame, *, cost_bps: float = 30.0
) -> pd.DataFrame:
    close = prepared.pivot(index="trade_date", columns="instrument_id", values="close").sort_index()
    open_ = prepared.pivot(index="trade_date", columns="instrument_id", values="open").reindex(
        close.index
    )
    by_date = {
        d: g.set_index("instrument_id")["target_weight"]
        for d, g in targets.groupby("effective_from")
    }
    current = pd.Series({**{s: 0.0 for s in close.columns}, "CASH.CNY": 1.0})
    rows = []
    for date in close.index:
        desired = by_date.get(date, current).reindex(current.index).fillna(0.0)
        turnover = float((desired - current).abs().sum())
        returns = (close.loc[date] / open_.loc[date] - 1).fillna(0.0)
        gross = float(sum(desired[s] * returns[s] for s in close.columns))
        cost = turnover * cost_bps / 10000
        rows.append(
            {
                "trade_date": date,
                "gross_return": gross,
                "turnover": turnover,
                "cost": cost,
                "net_return": gross - cost,
            }
        )
        current = desired
    result = pd.DataFrame(rows).set_index("trade_date")
    result["nav"] = cumulative_nav(result["net_return"])
    return result
