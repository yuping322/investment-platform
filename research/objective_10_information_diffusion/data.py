from __future__ import annotations

import numpy as np
import pandas as pd


SYMBOLS = tuple(f"EV.{i:02d}" for i in range(6))


def make_fixture(n_days: int = 120) -> pd.DataFrame:
    dates = pd.bdate_range("2021-03-01", periods=n_days)
    rows = []
    for i, symbol in enumerate(SYMBOLS):
        close = 50 + i * 2 + np.arange(n_days) * (0.015 + i * 0.001) + 0.4 * np.sin(np.arange(n_days) / 8 + i)
        for j, date in enumerate(dates):
            event = j % 20 == (i % 5)
            known = date.tz_localize("Asia/Shanghai") + pd.Timedelta(hours=17 if event else 16)
            rows.append({
                "trade_date": date,
                "instrument_id": symbol,
                "open": float(close[j] * (1 + 0.001 * np.cos(j + i))),
                "close": float(close[j]),
                "event_available": event,
                "event_strength": float(0.08 + i * 0.01) if event else 0.0,
                "known_at": known,
            })
    return pd.DataFrame(rows)


def prepare_data(raw: pd.DataFrame) -> pd.DataFrame:
    required = {"trade_date", "instrument_id", "open", "close", "event_available", "event_strength", "known_at"}
    if missing := required.difference(raw.columns):
        raise ValueError(f"missing columns: {sorted(missing)}")
    frame = raw.copy()
    frame["trade_date"] = pd.to_datetime(frame["trade_date"]).dt.normalize()
    frame["known_at"] = pd.to_datetime(frame["known_at"])
    if frame["known_at"].dt.tz is None:
        frame["known_at"] = frame["known_at"].dt.tz_localize("Asia/Shanghai")
    trade_day = frame["trade_date"].dt.tz_localize("Asia/Shanghai")
    if (frame["known_at"].dt.tz_convert("Asia/Shanghai") < trade_day).any():
        raise ValueError("known_at cannot precede trade_date")
    return frame.sort_values(["trade_date", "instrument_id"]).reset_index(drop=True)
