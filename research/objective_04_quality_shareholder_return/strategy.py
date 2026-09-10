from __future__ import annotations

import pandas as pd
from quant_core.factors.cross_section import cross_rank


def generate_targets(
    prepared: pd.DataFrame, *, rebalance_every: int = 20, top_n: int = 3
) -> pd.DataFrame:
    frame = prepared.copy()
    frame["score"] = (
        frame["quality"]
        + frame["cash_conversion"]
        - frame["leverage"]
        + frame["shareholder_return"]
    )
    panel = frame.pivot(index="trade_date", columns="instrument_id", values="score")
    ranks = cross_rank(panel)
    sessions = list(panel.index)
    rows = []
    for pos in range(0, len(sessions) - 1, rebalance_every):
        date = sessions[pos]
        effective = sessions[min(pos + 1, len(sessions) - 1)]
        chosen = ranks.loc[date].dropna().sort_values(ascending=False).head(top_n).index.tolist()
        weights = {s: 1 / len(chosen) for s in chosen} if chosen else {}
        for symbol in panel.columns:
            rows.append(
                {
                    "decision_at": date,
                    "effective_from": effective,
                    "instrument_id": symbol,
                    "target_weight": weights.get(symbol, 0.0),
                }
            )
        rows.append(
            {
                "decision_at": date,
                "effective_from": effective,
                "instrument_id": "CASH.CNY",
                "target_weight": 1 - sum(weights.values()),
            }
        )
    return pd.DataFrame(rows)
