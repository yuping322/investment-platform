from __future__ import annotations

import numpy as np
import pandas as pd


SYMBOLS = tuple(f"STK.{i:02d}" for i in range(6))


def make_fixture(n_days: int = 120) -> pd.DataFrame:
    dates = pd.bdate_range("2022-01-04", periods=n_days)
    rows: list[dict[str, object]] = []
    for i, symbol in enumerate(SYMBOLS):
        shock = 0.015 * np.sin(np.arange(n_days) / (2.5 + i))
        trend = (i - 2.5) * 0.00015 * np.arange(n_days)
        close = 30 + i * 4 + np.exp(trend + shock)
        open_ = close * (1 + 0.001 * np.cos(np.arange(n_days) + i))
        amount = 4_000_000 + i * 800_000 + 200_000 * np.sin(np.arange(n_days) / 9 + i)
        for j, date in enumerate(dates):
            rows.append({
                "trade_date": date,
                "instrument_id": symbol,
                "open": float(open_[j]),
                "close": float(close[j]),
                "amount": float(amount[j]),
                "turnover": float(0.08 + 0.01 * np.sin(j / 7 + i)),
                "st": False,
                "known_at": date.tz_localize("Asia/Shanghai") + pd.Timedelta(hours=16),
            })
    return pd.DataFrame(rows)


def prepare_data(raw: pd.DataFrame) -> pd.DataFrame:
    required = {"trade_date", "instrument_id", "open", "close", "amount", "turnover", "st", "known_at"}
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
