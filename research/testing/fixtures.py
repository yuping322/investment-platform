"""Synthetic inputs kept outside the twelve research implementations."""

from __future__ import annotations

import numpy as np
import pandas as pd


def _known(dates: pd.DatetimeIndex, hour: int = 16) -> pd.DatetimeIndex:
    return dates.tz_localize("Asia/Shanghai") + pd.Timedelta(hours=hour)


def make_fixture(label: str, n_days: int = 120) -> pd.DataFrame:
    builder = globals().get(f"fixture_{label}")
    if builder is None:
        raise ValueError(f"unknown fixture objective: {label}")
    return builder(n_days)


def fixture_01(n_days: int = 120) -> pd.DataFrame:
    dates = pd.bdate_range("2022-01-04", periods=n_days)
    rows = []
    for i in range(6):
        close = (
            30
            + i * 4
            + np.exp(
                (i - 2.5) * 0.00015 * np.arange(n_days)
                + 0.015 * np.sin(np.arange(n_days) / (2.5 + i))
            )
        )
        for j, date in enumerate(dates):
            rows.append(
                {
                    "trade_date": date,
                    "instrument_id": f"STK.{i:02d}",
                    "open": float(close[j] * (1 + 0.001 * np.cos(j + i))),
                    "close": float(close[j]),
                    "amount": float(4_000_000 + i * 800_000),
                    "turnover": float(0.08 + 0.01 * np.sin(j / 7 + i)),
                    "known_at": _known(dates)[j],
                }
            )
    return pd.DataFrame(rows)


def fixture_02(n_days: int = 140) -> pd.DataFrame:
    dates = pd.bdate_range("2021-01-04", periods=n_days)
    spot = 4000 + np.cumsum(2 * np.sin(np.arange(n_days) / 12) + 0.2)
    rows = []
    for i, contract in enumerate(("IF.NEAR", "IF.FAR")):
        expiry = (25 - np.arange(n_days) % 25) + i * 25
        close = spot + spot * 0.0004 * expiry + (0.03 if i == 0 else -0.02) * spot
        for j, date in enumerate(dates):
            rows.append(
                {
                    "trade_date": date,
                    "instrument_id": contract,
                    "contract_id": f"IF.TEST.{i}",
                    "open": float(close[j] * 0.999),
                    "close": float(close[j]),
                    "pre_settle": float(close[j] * 0.998),
                    "settle": float(close[j]),
                    "expiry": date + pd.Timedelta(days=int(expiry[j])),
                    "days_to_expiry": int(expiry[j]),
                    "multiplier": 300,
                    "known_at": _known(dates)[j],
                }
            )
    return pd.DataFrame(rows)


def fixture_03(n_days: int = 120) -> pd.DataFrame:
    dates = pd.bdate_range("2021-01-04", periods=n_days)
    rows = []
    for i in range(6):
        conversion = 80 + i * 2 + np.arange(n_days) * 0.03
        close = conversion + 20 + 2 * np.sin(np.arange(n_days) / 9 + i)
        for j, date in enumerate(dates):
            rows.append(
                {
                    "trade_date": date,
                    "instrument_id": f"CB.{i:02d}",
                    "open": float(close[j] * 1.0005),
                    "close": float(close[j]),
                    "conversion_value": float(conversion[j]),
                    "callable": bool(j > n_days * 0.85 and i == 0),
                    "eligible": True,
                    "known_at": _known(dates)[j],
                }
            )
    return pd.DataFrame(rows)


def fixture_04(n_days: int = 180) -> pd.DataFrame:
    dates = pd.bdate_range("2020-01-03", periods=n_days)
    rows = []
    for i in range(8):
        for j, date in enumerate(dates):
            close = 40 + i * 3 + j * (0.01 + i * 0.0008) + 0.3 * np.sin(j / 9 + i)
            report_date = date - pd.Timedelta(days=120)
            rows.append(
                {
                    "trade_date": date,
                    "instrument_id": f"Q.{i:02d}",
                    "open": close * (1 + 0.0004 * np.cos(j)),
                    "close": close,
                    "quality": 0.4 + i * 0.04,
                    "cash_conversion": 0.7 + i * 0.01,
                    "leverage": 0.9 - i * 0.025,
                    "shareholder_return": 0.01 + i * 0.002,
                    "report_date": report_date,
                    "announcement_date": report_date + pd.Timedelta(days=45),
                    "fundamental_known_at": report_date + pd.Timedelta(days=46, hours=8),
                    "known_at": _known(dates)[j],
                }
            )
    return pd.DataFrame(rows)


def fixture_05(n_days: int = 180) -> pd.DataFrame:
    dates = pd.bdate_range("2020-01-03", periods=n_days)
    rows = []
    for i, instrument in enumerate(("EQ.CN", "EQ.SMALL", "COMMODITY.GOLD", "BOND.GOV")):
        close = (
            100 + i * 10 + np.cumsum(0.08 * np.sin(np.arange(n_days) / (10 + i)) + 0.02 * (i - 1.5))
        )
        for j, date in enumerate(dates):
            rows.append(
                {
                    "trade_date": date,
                    "instrument_id": instrument,
                    "open": float(close[j] * 0.9995),
                    "close": float(close[j]),
                    "category": "rates" if instrument == "BOND.GOV" else "risk",
                    "eligible": True,
                    "known_at": _known(dates)[j],
                }
            )
    return pd.DataFrame(rows)


def fixture_06(n_days: int = 140) -> pd.DataFrame:
    if n_days < 40:
        raise ValueError("n_days must leave room for the signal warm-up")
    dates = pd.bdate_range("2021-01-04", periods=n_days)
    rows = []
    for i in range(6):
        close = (90 + i * 7) * np.exp(
            (i - 2) * 0.00035 * np.arange(n_days) + 0.004 * np.sin(np.arange(n_days) / (7 + i))
        )
        for j, date in enumerate(dates):
            rows.append(
                {
                    "trade_date": date,
                    "instrument_id": f"ETF.{i}",
                    "open": float(close[j] * (1 + 0.0005 * np.cos(j / 5 + i))),
                    "close": float(close[j]),
                    "amount": float(9_000_000 + i * 1_000_000),
                    "eligible": True,
                    "known_at": _known(dates)[j],
                }
            )
    return pd.DataFrame(rows)


def fixture_07(n_days: int = 120) -> pd.DataFrame:
    dates = pd.bdate_range("2021-01-04", periods=n_days)
    rows = []
    for i in range(4):
        close = (
            100
            + i * 5
            + np.arange(n_days) * (0.04 - i * 0.006)
            + np.sin(np.arange(n_days) / 10 + i)
        )
        for j, date in enumerate(dates):
            rows.append(
                {
                    "trade_date": date,
                    "instrument_id": f"IND.{i}",
                    "open": float(close[j] * 1.0004),
                    "close": float(close[j]),
                    "up_count": 20 + i,
                    "down_count": 10,
                    "unchanged_count": 0,
                    "constituent_count": 30 + i,
                    "constituent_ids": "|".join(
                        f"600{k:03d}.SH" for k in range(30 + i)
                    ),
                    "breadth": float((10 + i) / (30 + i)),
                    "membership_snapshot_at": _known(dates)[j],
                    "known_at": _known(dates)[j],
                }
            )
    return pd.DataFrame(rows)


def fixture_08(n_days: int = 100) -> pd.DataFrame:
    dates = pd.bdate_range("2021-01-04", periods=n_days)
    nav = 1 + np.cumsum(0.0005 + 0.002 * np.sin(np.arange(n_days) / 9))
    close = nav * (1 - 0.025 * np.exp(-np.arange(n_days) / 30))
    return pd.DataFrame(
        {
            "trade_date": dates,
            "instrument_id": "ETF.DYNAMIC",
            "open": close * 1.0005,
            "close": close,
            "nav": nav,
            "nav_date": dates - pd.Timedelta(days=1),
            "nav_known_at": _known(dates, 8),
            "redemption_available": True,
        }
    )


def fixture_09(n_days: int = 30) -> pd.DataFrame:
    rows = []
    for day, session in enumerate(pd.bdate_range("2022-01-04", periods=n_days)):
        for bar in range(8):
            timestamp = (session + pd.Timedelta(minutes=5 * bar + 9 * 60 + 30)).tz_localize(
                "Asia/Shanghai"
            )
            close = 100 + day * 0.02 + 0.08 * np.sin(bar / 2)
            rows.append(
                {
                    "session": session,
                    "timestamp": timestamp,
                    "bar": bar,
                    "instrument_id": "STK.DYNAMIC",
                    "open": close * 0.9995,
                    "close": close,
                    "amount": 10_000_000.0,
                }
            )
    return pd.DataFrame(rows)


def fixture_10(n_days: int = 120) -> pd.DataFrame:
    dates = pd.bdate_range("2021-03-01", periods=n_days)
    rows = []
    for i in range(6):
        close = 50 + i * 2 + np.arange(n_days) * 0.015
        for j, date in enumerate(dates):
            event = j % 20 == i % 5
            rows.append(
                {
                    "trade_date": date,
                    "instrument_id": f"EV.{i:02d}",
                    "open": float(close[j] * 0.999),
                    "close": float(close[j]),
                    "event_available": event,
                    "event_strength": 0.1 if event else 0.0,
                    "notice_titles": "event" if event else "",
                    "known_at": _known(dates)[j],
                }
            )
    return pd.DataFrame(rows)


def fixture_11(n_days: int = 100) -> pd.DataFrame:
    dates = pd.bdate_range("2021-01-04", periods=n_days)
    rows = []
    for i in range(3):
        a_close = 20 + i * 5 + np.cumsum(0.03 + 0.3 * np.sin(np.arange(n_days) / 14 + i))
        h_close = a_close / (0.9 * (1.05 + 0.04 * np.sin(np.arange(n_days) / 11 + i)))
        for j, date in enumerate(dates):
            rows.append(
                {
                    "trade_date": date,
                    "pair": f"AH.{i:02d}",
                    "a_instrument_id": f"6000{i}0.SH",
                    "h_instrument_id": f"0000{i}.HK",
                    "a_open": float(a_close[j] * 0.999),
                    "a_close": float(a_close[j]),
                    "h_open": float(h_close[j] * 0.999),
                    "h_close": float(h_close[j]),
                    "fx_open": 0.899,
                    "fx_close": 0.9,
                    "fx_buy": 0.898,
                    "fx_sell": 0.902,
                    "a_session": True,
                    "h_session": True,
                    "joint_session": True,
                    "a_cash_dividend_cny": 0.1 if j == 30 else 0.0,
                    "a_share_factor": 1.0,
                    "h_cash_dividend_hkd": 0.1 if j == 40 else 0.0,
                    "h_share_factor": 1.0,
                    "known_at": _known(dates)[j],
                }
            )
    return pd.DataFrame(rows)


def fixture_12(n_days: int = 140) -> pd.DataFrame:
    dates = pd.bdate_range("2021-01-04", periods=n_days)
    implied = 0.22 + 0.025 * np.sin(np.arange(n_days) / 11)
    realized = 0.18 + 0.02 * np.sin(np.arange(n_days) / 9 + 1)
    close = 100 * (1 + implied)
    return pd.DataFrame(
        {
            "trade_date": dates,
            "option_id": "OPT.TEST",
            "contract_month": "2109",
            "call_put": "C",
            "strike": 4000.0,
            "list_date": dates[0] - pd.Timedelta(days=30),
            "expiry": dates[-1] + pd.Timedelta(days=30),
            "days_to_expiry": (dates[-1] + pd.Timedelta(days=30) - dates).days,
            "multiplier": 100,
            "open": close * 0.998,
            "close": close,
            "pre_settle": close * 0.998,
            "settle": close,
            "volume": 100,
            "open_interest": 1000,
            "bid": close * 0.997,
            "ask": close * 1.003,
            "bid_size": 10,
            "ask_size": 10,
            "quote_observed_at": _known(dates, 15),
            "has_executable_quote": True,
            "spot": 4000.0,
            "rate_date": dates,
            "curve_3m": 0.02,
            "curve_6m": 0.022,
            "curve_1y": 0.024,
            "rate_tenor": "3M",
            "risk_free_rate": 0.02,
            "implied_vol": implied,
            "realized_vol": realized,
            "exchange_delta": 0.5,
            "delta": 0.5,
            "gamma": 0.02,
            "vega": 0.12,
            "known_at": _known(dates),
        }
    )
