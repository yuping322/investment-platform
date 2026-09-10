from __future__ import annotations

import pandas as pd
from quant_core.factors.cross_section import cross_rank
from quant_core.indicators.trend import momentum

from .data import next_session_map


def generate_targets(
    prepared: pd.DataFrame, *, window: int = 20, top_n: int = 2, threshold: float = 0.5
) -> pd.DataFrame:
    if window <= 1 or top_n <= 0:
        raise ValueError("window and top_n must be positive")
    prices = prepared.pivot(
        index="trade_date", columns="instrument_id", values="close"
    ).sort_index()
    momentum_panel = prices.apply(lambda series: momentum(series, window=window))
    absolute_trend = prices > prices.rolling(window=window, min_periods=window).mean()
    eligibility = (
        prepared.pivot(index="trade_date", columns="instrument_id", values="eligible")
        .reindex_like(prices)
        .fillna(False)
    )
    ranks = cross_rank(momentum_panel)
    next_sessions = next_session_map(prepared)
    rows: list[dict[str, object]] = []
    for decision_at, score_row in ranks.iterrows():
        effective = next_sessions.get(decision_at)
        if effective is None:
            continue
        valid = score_row[
            absolute_trend.loc[decision_at] & eligibility.loc[decision_at]
        ].dropna()
        chosen = valid[valid >= threshold].sort_values(ascending=False).head(top_n).index.tolist()
        weights = {symbol: 1.0 / len(chosen) for symbol in chosen} if chosen else {}
        for symbol in prices.columns:
            rows.append(
                {
                    "decision_at": decision_at,
                    "effective_from": effective,
                    "instrument_id": symbol,
                    "target_weight": float(weights.get(symbol, 0.0)),
                }
            )
        rows.append(
            {
                "decision_at": decision_at,
                "effective_from": effective,
                "instrument_id": "CASH.CNY",
                "target_weight": float(1.0 - sum(weights.values())),
            }
        )
    targets = pd.DataFrame(rows)
    if targets.empty:
        raise ValueError("no targets produced; lower threshold or window")
    return targets
