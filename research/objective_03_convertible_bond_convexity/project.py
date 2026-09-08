from __future__ import annotations

import numpy as np
import pandas as pd
from quant_core.evaluation.performance import cumulative_nav, max_drawdown, sharpe_ratio
from quant_core.factors.cross_section import cross_rank


SYMBOLS = tuple(f"CB.{i:02d}" for i in range(6))


def make_fixture(n_days: int = 120) -> pd.DataFrame:
    dates = pd.bdate_range("2021-01-04", periods=n_days)
    rows = []
    for i, symbol in enumerate(SYMBOLS):
        stock = 90 + i * 3 + np.arange(n_days) * (0.02 + i * 0.001) + np.sin(np.arange(n_days) / 13 + i)
        conversion = 80 + i * 2 + stock * (0.35 + i * 0.01)
        price = conversion + 92 + 2 * np.sin(np.arange(n_days) / 9 + i)
        for j, date in enumerate(dates):
            rows.append({
                "trade_date": date, "instrument_id": symbol,
                "open": float(price[j] * 1.0005), "close": float(price[j]),
                "conversion_value": float(conversion[j]), "balance": float(100 + i * 10),
                "callable": bool(j > n_days * 0.85 and i == 0),
                "known_at": date.tz_localize("Asia/Shanghai") + pd.Timedelta(hours=16),
            })
    return pd.DataFrame(rows)


def prepare_data(raw: pd.DataFrame) -> pd.DataFrame:
    required = {"trade_date", "instrument_id", "open", "close", "conversion_value", "balance", "callable", "known_at"}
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


def generate_targets(prepared: pd.DataFrame, *, top_n: int = 2) -> pd.DataFrame:
    frame = prepared.copy()
    frame["double_low"] = frame["close"] + frame["close"] / frame["conversion_value"] * 100
    # Lower double-low score is preferred; callable instruments are excluded.
    panel = frame.pivot(index="trade_date", columns="instrument_id", values="double_low")
    ranks = cross_rank(-panel)
    sessions = list(panel.index)
    rows = []
    for i, date in enumerate(sessions[:-1]):
        selected = [s for s in ranks.loc[date].dropna().sort_values(ascending=False).index if not bool(frame[(frame.trade_date == date) & (frame.instrument_id == s)]["callable"].iloc[0])][:top_n]
        weights = {s: 1 / len(selected) for s in selected} if selected else {}
        for symbol in panel.columns:
            rows.append({"decision_at": date, "effective_from": sessions[i + 1], "instrument_id": symbol, "target_weight": weights.get(symbol, 0.0)})
        rows.append({"decision_at": date, "effective_from": sessions[i + 1], "instrument_id": "CASH.CNY", "target_weight": 1 - sum(weights.values())})
    return pd.DataFrame(rows)


def run_backtest(prepared: pd.DataFrame, targets: pd.DataFrame, *, cost_bps: float = 18.0) -> pd.DataFrame:
    close = prepared.pivot(index="trade_date", columns="instrument_id", values="close").sort_index()
    open_ = prepared.pivot(index="trade_date", columns="instrument_id", values="open").reindex(close.index)
    by_date = {d: g.set_index("instrument_id")["target_weight"] for d, g in targets.groupby("effective_from")}
    current = pd.Series({**{s: 0.0 for s in close.columns}, "CASH.CNY": 1.0})
    rows = []
    for date in close.index:
        desired = by_date.get(date, current).reindex(current.index).fillna(0)
        turnover = float((desired - current).abs().sum())
        gross = float(sum(desired[s] * (close.loc[date, s] / open_.loc[date, s] - 1) for s in close.columns))
        cost = turnover * cost_bps / 10000
        rows.append({"trade_date": date, "gross_return": gross, "turnover": turnover, "cost": cost, "net_return": gross - cost})
        current = desired
    result = pd.DataFrame(rows).set_index("trade_date")
    result["nav"] = cumulative_nav(result["net_return"])
    return result


def summarize(result: pd.DataFrame) -> dict[str, float | str]:
    return {"decision": "CONTINUE" if result["nav"].iloc[-1] > 1 else "STOP", "total_return": float(result["nav"].iloc[-1] - 1), "sharpe": sharpe_ratio(result["net_return"], periods_per_year=252), "max_drawdown": max_drawdown(result["net_return"])}
