from __future__ import annotations

import numpy as np
import pandas as pd
from quant_core.evaluation.performance import cumulative_nav, max_drawdown, sharpe_ratio


def make_fixture(n_days: int = 30, bars_per_day: int = 8) -> pd.DataFrame:
    rows = []
    sessions = pd.bdate_range("2022-01-04", periods=n_days)
    for day, session in enumerate(sessions):
        for bar in range(bars_per_day):
            ts = session + pd.Timedelta(minutes=30 * bar + 9 * 60 + 30)
            close = 100 + day * 0.02 + 0.08 * np.sin(bar / 2) + 0.01 * day * (bar == 2)
            rows.append({"session": session, "timestamp": ts, "bar": bar, "open": close * 0.9995, "close": close, "amount": 10_000_000.0})
    return pd.DataFrame(rows)


def prepare_data(raw: pd.DataFrame) -> pd.DataFrame:
    required = {"session", "timestamp", "bar", "open", "close", "amount"}
    if missing := required.difference(raw.columns):
        raise ValueError(f"missing columns: {sorted(missing)}")
    frame = raw.copy()
    frame["session"] = pd.to_datetime(frame["session"]).dt.normalize()
    frame["timestamp"] = pd.to_datetime(frame["timestamp"])
    if frame["timestamp"].dt.tz is None:
        frame["timestamp"] = frame["timestamp"].dt.tz_localize("Asia/Shanghai")
    if frame.duplicated(["session", "bar"]).any():
        raise ValueError("duplicate intraday bars")
    return frame.sort_values("timestamp").reset_index(drop=True)


def generate_targets(prepared: pd.DataFrame, *, entry_bar: int = 2, exit_bar: int = 5) -> pd.DataFrame:
    rows = []
    for row in prepared.itertuples(index=False):
        target = 1.0 if entry_bar <= row.bar < exit_bar else 0.0
        rows.append({"decision_at": row.timestamp, "effective_from": row.timestamp + pd.Timedelta(minutes=1), "instrument_id": "ETF.INTRA", "target_weight": target})
        rows.append({"decision_at": row.timestamp, "effective_from": row.timestamp + pd.Timedelta(minutes=1), "instrument_id": "CASH.CNY", "target_weight": 1 - target})
    return pd.DataFrame(rows)


def run_backtest(prepared: pd.DataFrame, targets: pd.DataFrame, *, cost_bps: float = 2.0) -> pd.DataFrame:
    frame = prepared.sort_values("timestamp").set_index("timestamp")
    by_date = {d: g.set_index("instrument_id")["target_weight"] for d, g in targets.groupby("effective_from")}
    current = pd.Series({"ETF.INTRA": 0.0, "CASH.CNY": 1.0})
    rows = []
    for ts, row in frame.iterrows():
        desired = by_date.get(ts, current).reindex(current.index).fillna(0)
        turnover = float((desired - current).abs().sum())
        gross = float(desired["ETF.INTRA"] * (row["close"] / row["open"] - 1))
        cost = turnover * cost_bps / 10000
        rows.append({"timestamp": ts, "gross_return": gross, "turnover": turnover, "cost": cost, "net_return": gross - cost})
        current = desired
    result = pd.DataFrame(rows).set_index("timestamp")
    result["nav"] = cumulative_nav(result["net_return"])
    return result


def summarize(result: pd.DataFrame) -> dict[str, float | str]:
    return {"decision": "CONTINUE" if result["nav"].iloc[-1] > 1 else "STOP", "total_return": float(result["nav"].iloc[-1] - 1), "sharpe": sharpe_ratio(result["net_return"], periods_per_year=252 * 8), "max_drawdown": max_drawdown(result["net_return"])}
