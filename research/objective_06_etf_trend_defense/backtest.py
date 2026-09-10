from __future__ import annotations

import pandas as pd
from quant_core.evaluation.performance import cumulative_nav
from quant_core.execution.cost import tiered_slippage


def run_backtest(
    prepared: pd.DataFrame,
    targets: pd.DataFrame,
    *,
    commission_bps: float = 2.0,
    slippage_tiers: tuple[tuple[float, float], ...] = ((0.5, 3.0), (0.8, 2.0)),
    default_slippage_bps: float = 6.0,
) -> pd.DataFrame:
    prices = prepared.pivot(
        index="trade_date", columns="instrument_id", values="close"
    ).sort_index()
    opens = prepared.pivot(index="trade_date", columns="instrument_id", values="open").reindex(
        prices.index
    )
    amounts = prepared.pivot(index="trade_date", columns="instrument_id", values="amount").reindex(
        prices.index
    )
    target_by_effective = {
        date: group.set_index("instrument_id")["target_weight"]
        for date, group in targets.groupby("effective_from")
    }
    current = pd.Series({**{symbol: 0.0 for symbol in prices.columns}, "CASH.CNY": 1.0})
    records: list[dict[str, object]] = []
    for date in prices.index:
        desired = target_by_effective.get(date, current).reindex(current.index).fillna(0.0)
        delta = desired - current
        turnover = float(delta.abs().sum())
        ranks = amounts.loc[date].rank(pct=True).reindex(prices.columns).fillna(0.0)
        slip = tiered_slippage(
            ranks.to_numpy(dtype=float), tiers=slippage_tiers, default_bps=default_slippage_bps
        )
        cost = float(
            sum(
                abs(delta[symbol]) * (commission_bps + slip[i]) / 10000.0
                for i, symbol in enumerate(prices.columns)
            )
        )
        day_returns = (prices.loc[date] / opens.loc[date] - 1.0).fillna(0.0)
        gross_return = float(
            sum(
                desired.get(symbol, 0.0) * day_returns.get(symbol, 0.0) for symbol in prices.columns
            )
        )
        net_return = gross_return - cost
        records.append(
            {
                "trade_date": date,
                "gross_return": gross_return,
                "turnover": turnover,
                "cost": cost,
                "net_return": net_return,
            }
        )
        current = desired
    result = pd.DataFrame(records).set_index("trade_date")
    result["nav"] = cumulative_nav(result["net_return"], initial=1.0)
    return result
