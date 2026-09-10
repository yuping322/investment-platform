from __future__ import annotations

import pandas as pd


def prepare_data(raw: pd.DataFrame) -> pd.DataFrame:
    required = {
        "trade_date",
        "instrument_id",
        "open",
        "close",
        "quality",
        "cash_conversion",
        "leverage",
        "shareholder_return",
        "report_date",
        "announcement_date",
        "fundamental_known_at",
        "known_at",
    }
    if missing := required.difference(raw.columns):
        raise ValueError(f"missing columns: {sorted(missing)}")
    frame = raw.copy()
    frame["trade_date"] = pd.to_datetime(frame["trade_date"]).dt.normalize()
    frame["report_date"] = pd.to_datetime(frame["report_date"])
    frame["announcement_date"] = pd.to_datetime(frame["announcement_date"])
    frame["fundamental_known_at"] = pd.to_datetime(frame["fundamental_known_at"])
    frame["known_at"] = pd.to_datetime(frame["known_at"])
    if frame["known_at"].dt.tz is None:
        frame["known_at"] = frame["known_at"].dt.tz_localize("Asia/Shanghai")
    trade_day = frame["trade_date"].dt.tz_localize("Asia/Shanghai")
    if (frame["known_at"].dt.tz_convert("Asia/Shanghai") < trade_day).any():
        raise ValueError("known_at cannot precede trade_date")
    if (frame["fundamental_known_at"] > frame["trade_date"]).any():
        raise ValueError("fundamentals are not available by trade_date")
    if (frame["fundamental_known_at"] < frame["announcement_date"]).any():
        raise ValueError("fundamentals cannot be known before their actual announcement")
    return frame.sort_values(["trade_date", "instrument_id"]).reset_index(drop=True)
