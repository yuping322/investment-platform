from __future__ import annotations

import pandas as pd


def generate_targets(prepared: pd.DataFrame, *, hold_days: int = 3) -> pd.DataFrame:
    sessions = sorted(prepared["trade_date"].unique())
    symbols = sorted(prepared["instrument_id"].unique())
    by_date = prepared.set_index(["trade_date", "instrument_id"])
    rows = []
    for i, date in enumerate(sessions[:-1]):
        effective = sessions[i + 1]
        events = by_date.loc[date]
        selected = events[events["event_available"] & (events["event_strength"] > 0.08)].index.tolist()
        # Fixed holding is represented by the signal for this compact research fixture.
        if i % max(hold_days, 1) != 0:
            selected = []
        weights = {s: 1 / len(selected) for s in selected} if selected else {}
        for symbol in symbols:
            rows.append({"decision_at": date, "effective_from": effective, "instrument_id": symbol, "target_weight": weights.get(symbol, 0.0)})
        rows.append({"decision_at": date, "effective_from": effective, "instrument_id": "CASH.CNY", "target_weight": 1 - sum(weights.values())})
    return pd.DataFrame(rows)
