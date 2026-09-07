from __future__ import annotations

import numpy as np
import pandas as pd


SYMBOLS = tuple(f"Q.{i:02d}" for i in range(8))


def make_fixture(n_days: int = 180) -> pd.DataFrame:
    dates = pd.bdate_range("2020-01-03", periods=n_days)
    rows = []
    for i, symbol in enumerate(SYMBOLS):
        for j, date in enumerate(dates):
            update = j // 45
            quality = 0.4 + i * 0.04 + update * 0.005
            cash_conversion = 0.7 + ((i * 3) % 5) * 0.03
            leverage = 0.9 - i * 0.025
            shareholder_return = 0.01 + i * 0.002
            close = 40 + i * 3 + j * (0.01 + i * 0.0008) + 0.3 * np.sin(j / 9 + i)
            rows.append({
                "trade_date": date,
                "instrument_id": symbol,
                "open": close * (1 + 0.0004 * np.cos(j)),
                "close": close,
                "quality": quality,
                "cash_conversion": cash_conversion,
                "leverage": leverage,
                "shareholder_return": shareholder_return,
                "announcement_at": date - pd.Timedelta(days=1),
                "known_at": date.tz_localize("Asia/Shanghai") + pd.Timedelta(hours=8),
            })
    return pd.DataFrame(rows)


def prepare_data(raw: pd.DataFrame) -> pd.DataFrame:
    required = {"trade_date", "instrument_id", "open", "close", "quality", "cash_conversion", "leverage", "shareholder_return", "announcement_at", "known_at"}
    if missing := required.difference(raw.columns):
        raise ValueError(f"missing columns: {sorted(missing)}")
    frame = raw.copy()
    frame["trade_date"] = pd.to_datetime(frame["trade_date"]).dt.normalize()
    frame["announcement_at"] = pd.to_datetime(frame["announcement_at"])
    frame["known_at"] = pd.to_datetime(frame["known_at"])
    if frame["known_at"].dt.tz is None:
        frame["known_at"] = frame["known_at"].dt.tz_localize("Asia/Shanghai")
    announcement_day = frame["announcement_at"].dt.normalize().dt.tz_localize("Asia/Shanghai")
    if (frame["known_at"].dt.tz_convert("Asia/Shanghai") < announcement_day).any():
        raise ValueError("known_at cannot precede announcement_at")
    return frame.sort_values(["trade_date", "instrument_id"]).reset_index(drop=True)
