from __future__ import annotations

import numpy as np
import pandas as pd
from quant_core.evaluation.performance import cumulative_nav, max_drawdown, sharpe_ratio


CONTRACTS = ("IF.NEAR", "IF.FAR")


def make_fixture(n_days: int = 140) -> pd.DataFrame:
    dates = pd.bdate_range("2021-01-04", periods=n_days)
    spot = 4000 + np.cumsum(2.0 * np.sin(np.arange(n_days) / 12) + 0.2)
    rows = []
    for i, contract in enumerate(CONTRACTS):
        days_to_expiry = (25 - (np.arange(n_days) % 25)) + i * 25
        fair_basis = spot * (0.0004 * days_to_expiry)
        basis_error = (0.03 if i == 0 else -0.02) * spot + 5 * np.sin(np.arange(n_days) / 7)
        price = spot + fair_basis + basis_error
        for j, date in enumerate(dates):
            rows.append({"trade_date": date, "instrument_id": contract, "close": float(price[j]), "days_to_expiry": int(days_to_expiry[j]), "multiplier": 300, "margin_rate": 0.12, "known_at": date.tz_localize("Asia/Shanghai") + pd.Timedelta(hours=16)})
    return pd.DataFrame(rows)


def prepare_data(raw: pd.DataFrame) -> pd.DataFrame:
    required = {"trade_date", "instrument_id", "close", "days_to_expiry", "multiplier", "margin_rate", "known_at"}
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


def generate_targets(prepared: pd.DataFrame, *, entry_z: float = 0.5) -> pd.DataFrame:
    panel = prepared.pivot(index="trade_date", columns="instrument_id", values="close").sort_index()
    spread = panel["IF.FAR"] - panel["IF.NEAR"]
    z = (spread - spread.rolling(20).mean()) / spread.rolling(20).std()
    sessions = list(panel.index)
    rows = []
    for i, date in enumerate(sessions[:-1]):
        signal = 0.0 if pd.isna(z.loc[date]) or abs(z.loc[date]) < entry_z else (-0.25 if z.loc[date] > 0 else 0.25)
        # Positive signal means long the far contract and short the near contract.
        weights = {"IF.NEAR": -signal, "IF.FAR": signal}
        for symbol in CONTRACTS:
            rows.append({"decision_at": date, "effective_from": sessions[i + 1], "instrument_id": symbol, "target_weight": weights[symbol]})
        rows.append({"decision_at": date, "effective_from": sessions[i + 1], "instrument_id": "CASH.CNY", "target_weight": 1.0})
    return pd.DataFrame(rows)


def run_backtest(prepared: pd.DataFrame, targets: pd.DataFrame, *, cost_bps: float = 5.0) -> pd.DataFrame:
    panel = prepared.pivot(index="trade_date", columns="instrument_id", values="close").sort_index()
    returns = panel.pct_change().fillna(0.0)
    by_date = {d: g.set_index("instrument_id")["target_weight"] for d, g in targets.groupby("effective_from")}
    current = pd.Series({"IF.NEAR": 0.0, "IF.FAR": 0.0, "CASH.CNY": 1.0})
    rows = []
    for date in panel.index:
        desired = by_date.get(date, current).reindex(current.index).fillna(0)
        turnover = float((desired - current).abs().sum())
        gross = float(sum(desired[s] * returns.loc[date, s] for s in CONTRACTS))
        cost = turnover * cost_bps / 10000
        rows.append({"trade_date": date, "gross_return": gross, "turnover": turnover, "cost": cost, "net_return": gross - cost})
        current = desired
    result = pd.DataFrame(rows).set_index("trade_date")
    result["nav"] = cumulative_nav(result["net_return"])
    return result


def summarize(result: pd.DataFrame) -> dict[str, float | str]:
    return {"decision": "CONTINUE" if result["nav"].iloc[-1] > 1 else "STOP", "total_return": float(result["nav"].iloc[-1] - 1), "sharpe": sharpe_ratio(result["net_return"], periods_per_year=252), "max_drawdown": max_drawdown(result["net_return"])}
