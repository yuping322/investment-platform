from __future__ import annotations

from itertools import pairwise

import pandas as pd


def prepare_data(raw: pd.DataFrame) -> pd.DataFrame:
    required = {
        "trade_date",
        "instrument_id",
        "open",
        "close",
        "amount",
        "eligible",
        "known_at",
    }
    missing = required.difference(raw.columns)
    if missing:
        raise ValueError(f"missing required columns: {sorted(missing)}")
    frame = raw.copy()
    frame["trade_date"] = pd.to_datetime(frame["trade_date"]).dt.normalize()
    frame["known_at"] = pd.to_datetime(frame["known_at"])
    if frame["known_at"].dt.tz is None:
        frame["known_at"] = frame["known_at"].dt.tz_localize("Asia/Shanghai")
    frame = frame.sort_values(["trade_date", "instrument_id"]).reset_index(drop=True)
    if frame.duplicated(["trade_date", "instrument_id"]).any():
        raise ValueError("duplicate (trade_date, instrument_id)")
    if (
        frame["known_at"].dt.tz_convert("Asia/Shanghai").dt.normalize()
        < frame["trade_date"].dt.tz_localize("Asia/Shanghai")
    ).any():
        raise ValueError("known_at cannot precede trade_date")
    return frame


def next_session_map(prepared: pd.DataFrame) -> dict[pd.Timestamp, pd.Timestamp]:
    sessions = sorted(prepared["trade_date"].drop_duplicates())
    return dict(pairwise(sessions))
