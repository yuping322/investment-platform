from __future__ import annotations

import pandas as pd
from quant_core.factors.cross_section import cross_rank
from quant_core.indicators.trend import bias


def generate_targets(
    prepared: pd.DataFrame, *, window: int = 10, top_n: int = 2, max_turnover: float = 0.15
) -> pd.DataFrame:
    prices = prepared.pivot(
        index="trade_date", columns="instrument_id", values="close"
    ).sort_index()
    turnover = prepared.pivot(
        index="trade_date", columns="instrument_id", values="turnover"
    ).reindex(prices.index)
    # A more negative bias is the candidate signal. The data boundary already
    # supplies only securities eligible in that point-in-time session.
    signal = -prices.apply(lambda series: bias(series, window=window))
    signal = signal.where(turnover <= max_turnover)
    ranks = cross_rank(signal)
    sessions = list(prices.index)
    rows: list[dict[str, object]] = []
    for i, decision_at in enumerate(sessions[:-1]):
        valid = ranks.loc[decision_at].dropna().sort_values(ascending=False).head(top_n)
        chosen = valid.index.tolist()
        weights = {symbol: 1 / len(chosen) for symbol in chosen} if chosen else {}
        for symbol in prices.columns:
            rows.append(
                {
                    "decision_at": decision_at,
                    "effective_from": sessions[i + 1],
                    "instrument_id": symbol,
                    "target_weight": float(weights.get(symbol, 0.0)),
                }
            )
        rows.append(
            {
                "decision_at": decision_at,
                "effective_from": sessions[i + 1],
                "instrument_id": "CASH.CNY",
                "target_weight": float(1 - sum(weights.values())),
            }
        )
    return pd.DataFrame(rows)
