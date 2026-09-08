from __future__ import annotations

import numpy as np
import pandas as pd
from quant_core.evaluation.performance import cumulative_nav, max_drawdown, sharpe_ratio


def make_fixture(n_days: int = 140) -> pd.DataFrame:
    dates = pd.bdate_range("2021-01-04", periods=n_days)
    implied = 0.22 + 0.025 * np.sin(np.arange(n_days) / 11)
    realized = 0.18 + 0.02 * np.sin(np.arange(n_days) / 9 + 1)
    return pd.DataFrame({
        "trade_date": dates,
        "option_id": "OPT.ETF.90D.ATM",
        "implied_vol": implied,
        "realized_vol": realized,
        "delta": 0.5,
        "gamma": 0.02,
        "vega": 0.12,
        "margin": 0.2,
        "bid": 1.0 + implied,
        "ask": 1.02 + implied,
        "known_at": dates.tz_localize("Asia/Shanghai") + pd.Timedelta(hours=16),
    })


def prepare_data(raw: pd.DataFrame) -> pd.DataFrame:
    required = {"trade_date", "option_id", "implied_vol", "realized_vol", "delta", "gamma", "vega", "margin", "bid", "ask", "known_at"}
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
    if (frame["ask"] < frame["bid"]).any() or (frame["margin"] <= 0).any():
        raise ValueError("invalid option quote or margin")
    return frame.sort_values("trade_date").reset_index(drop=True)


def generate_targets(prepared: pd.DataFrame, *, threshold: float = 0.02) -> pd.DataFrame:
    frame = prepared.copy()
    edge = frame["implied_vol"] - frame["realized_vol"]
    rows = []
    dates = list(frame.trade_date)
    for i, row in frame.iloc[:-1].iterrows():
        # Long the limited-loss volatility spread only when the observed edge is cheap.
        weight = 0.25 if edge.iloc[i] < -threshold else 0.0
        rows.extend([
            {"decision_at": row.trade_date, "effective_from": dates[i + 1], "instrument_id": "OPTION.01", "target_weight": weight},
            {"decision_at": row.trade_date, "effective_from": dates[i + 1], "instrument_id": "CASH.CNY", "target_weight": 1 - weight},
        ])
    return pd.DataFrame(rows)


def run_backtest(prepared: pd.DataFrame, targets: pd.DataFrame, *, cost_bps: float = 35.0) -> pd.DataFrame:
    frame = prepared.set_index("trade_date")
    by_date = {d: g.set_index("instrument_id")["target_weight"] for d, g in targets.groupby("effective_from")}
    current = pd.Series({"OPTION.01": 0.0, "CASH.CNY": 1.0})
    rows = []
    for date, row in frame.iterrows():
        desired = by_date.get(date, current).reindex(current.index).fillna(0)
        turnover = float((desired - current).abs().sum())
        option_move = float(row["realized_vol"] - row["implied_vol"])
        gross = float(desired["OPTION.01"] * option_move)
        cost = turnover * cost_bps / 10000
        rows.append({"trade_date": date, "gross_return": gross, "turnover": turnover, "cost": cost, "net_return": gross - cost})
        current = desired
    result = pd.DataFrame(rows).set_index("trade_date")
    result["nav"] = cumulative_nav(result["net_return"])
    return result


def summarize(result: pd.DataFrame) -> dict[str, float | str]:
    return {"decision": "CONTINUE" if result["nav"].iloc[-1] > 1 else "STOP", "total_return": float(result["nav"].iloc[-1] - 1), "sharpe": sharpe_ratio(result["net_return"], periods_per_year=252), "max_drawdown": max_drawdown(result["net_return"])}
