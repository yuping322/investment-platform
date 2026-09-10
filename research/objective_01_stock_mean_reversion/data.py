from __future__ import annotations

import pandas as pd


def prepare_data(raw: pd.DataFrame) -> pd.DataFrame:
    required = {"trade_date", "instrument_id", "open", "close", "amount", "turnover", "known_at"}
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
    if frame.duplicated(["trade_date", "instrument_id"]).any():
        raise ValueError("duplicate security observations")
    return frame.sort_values(["trade_date", "instrument_id"]).reset_index(drop=True)
