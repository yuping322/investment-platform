from __future__ import annotations

import numpy as np
import pandas as pd
from quant_core.evaluation.performance import cumulative_nav, max_drawdown, sharpe_ratio


def make_fixture(n_days: int = 100) -> pd.DataFrame:
    dates = pd.bdate_range("2021-01-04", periods=n_days)
    rows = []
    for i in range(3):
        a = 20 + i * 5 + np.cumsum(0.03 + 0.3 * np.sin(np.arange(n_days) / 14 + i))
        h = a * (1.05 + 0.04 * np.sin(np.arange(n_days) / 11 + i))
        fx = 6.4 + 0.01 * np.sin(np.arange(n_days) / 20)
        for j, date in enumerate(dates):
            rows.append({"trade_date": date, "pair": f"AH.{i:02d}", "a_price": float(a[j]), "h_price": float(h[j]), "fx": float(fx[j]), "dividend_tax": 0.1, "borrow_available": True, "known_at": date.tz_localize("Asia/Shanghai") + pd.Timedelta(hours=16)})
    return pd.DataFrame(rows)


def prepare_data(raw: pd.DataFrame) -> pd.DataFrame:
    required = {"trade_date", "pair", "a_price", "h_price", "fx", "dividend_tax", "borrow_available", "known_at"}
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
    frame["adjusted_h"] = frame["h_price"] * frame["fx"] * (1 - frame["dividend_tax"])
    frame["spread"] = frame["a_price"] / frame["adjusted_h"] - 1
    return frame.sort_values(["trade_date", "pair"]).reset_index(drop=True)


def generate_targets(prepared: pd.DataFrame, *, window: int = 20, threshold: float = 0.02) -> pd.DataFrame:
    pair_signals: dict[str, dict[pd.Timestamp, float]] = {}
    for pair, group in prepared.groupby("pair", sort=True):
        group = group.set_index("trade_date").sort_index()
        mean = group["spread"].rolling(window).mean()
        std = group["spread"].rolling(window).std()
        z = (group["spread"] - mean) / std
        dates = list(group.index)
        pair_signals[pair] = {
            date: 0.0
            if pd.isna(z.loc[date])
            or abs(group.loc[date, "spread"] - mean.loc[date]) < threshold
            or not group.loc[date, "borrow_available"]
            else (-0.2 if z.loc[date] > 0 else 0.2)
            for date in dates[:-1]
        }
    rows = []
    all_dates = sorted(prepared["trade_date"].unique())
    for i, date in enumerate(all_dates[:-1]):
        for pair in sorted(pair_signals):
            signal = pair_signals[pair].get(date, 0.0)
            rows.extend([
                {"decision_at": date, "effective_from": all_dates[i + 1], "instrument_id": f"{pair}.A", "target_weight": signal},
                {"decision_at": date, "effective_from": all_dates[i + 1], "instrument_id": f"{pair}.H", "target_weight": -signal},
            ])
        rows.append({"decision_at": date, "effective_from": all_dates[i + 1], "instrument_id": "CASH.CNY", "target_weight": 1.0})
    return pd.DataFrame(rows)


def run_backtest(prepared: pd.DataFrame, targets: pd.DataFrame, *, cost_bps: float = 25.0) -> pd.DataFrame:
    pairs = prepared.pivot(index="trade_date", columns="pair", values="spread").sort_index()
    by_date = {d: g.set_index("instrument_id")["target_weight"] for d, g in targets.groupby("effective_from")}
    symbols = list(targets.instrument_id.unique())
    current = pd.Series(0.0, index=symbols)
    rows = []
    for date in pairs.index:
        desired = by_date.get(date, current).reindex(current.index).fillna(0)
        # Spread change is the pair P&L proxy; the fixture deliberately keeps it explicit.
        gross = 0.0
        for pair in pairs.columns:
            signal = desired.get(f"{pair}.A", 0.0)
            previous = pairs.loc[:date, pair].diff().iloc[-1]
            gross += float(-signal * (previous if pd.notna(previous) else 0.0))
        turnover = float((desired - current).abs().sum())
        cost = turnover * cost_bps / 10000
        rows.append({"trade_date": date, "gross_return": gross, "turnover": turnover, "cost": cost, "net_return": gross - cost})
        current = desired
    result = pd.DataFrame(rows).set_index("trade_date")
    result["nav"] = cumulative_nav(result["net_return"])
    return result


def summarize(result: pd.DataFrame) -> dict[str, float | str]:
    return {"decision": "CONTINUE" if result["nav"].iloc[-1] > 1 else "STOP", "total_return": float(result["nav"].iloc[-1] - 1), "sharpe": sharpe_ratio(result["net_return"], periods_per_year=252), "max_drawdown": max_drawdown(result["net_return"])}
