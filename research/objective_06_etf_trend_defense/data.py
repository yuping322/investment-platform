from __future__ import annotations

import numpy as np
import pandas as pd


SYMBOLS = ("ETF.A", "ETF.B", "ETF.C", "ETF.D", "ETF.E", "ETF.F")


def make_fixture(n_days: int = 140) -> pd.DataFrame:
    """Return deterministic market-shaped data for tests and smoke runs."""
    if n_days < 40:
        raise ValueError("n_days must leave room for the signal warm-up")
    dates = pd.bdate_range("2021-01-04", periods=n_days)
    rows: list[dict[str, object]] = []
    for i, symbol in enumerate(SYMBOLS):
        base = 90.0 + i * 7.0
        slope = (i - 2.0) * 0.00035
        wave = 0.004 * np.sin(np.arange(n_days) / (7.0 + i))
        close = base * np.exp(slope * np.arange(n_days) + wave)
        open_ = close * (1.0 + 0.0005 * np.cos(np.arange(n_days) / 5.0 + i))
        amount = (8_000_000.0 + (i + 1) * 1_000_000.0) * (
            1.0 + 0.08 * np.sin(np.arange(n_days) / 11.0 + i)
        )
        for j, date in enumerate(dates):
            rows.append(
                {
                    "trade_date": date,
                    "instrument_id": symbol,
                    "open": float(open_[j]),
                    "close": float(close[j]),
                    "amount": float(amount[j]),
                    "known_at": date.tz_localize("Asia/Shanghai") + pd.Timedelta(hours=16),
                }
            )
    return pd.DataFrame(rows)


def prepare_data(raw: pd.DataFrame) -> pd.DataFrame:
    required = {"trade_date", "instrument_id", "open", "close", "amount", "known_at"}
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
    if (frame["known_at"].dt.tz_convert("Asia/Shanghai").dt.normalize() < frame["trade_date"].dt.tz_localize("Asia/Shanghai")).any():
        raise ValueError("known_at cannot precede trade_date")
    return frame


def next_session_map(prepared: pd.DataFrame) -> dict[pd.Timestamp, pd.Timestamp]:
    sessions = sorted(prepared["trade_date"].drop_duplicates())
    return dict(zip(sessions[:-1], sessions[1:]))
