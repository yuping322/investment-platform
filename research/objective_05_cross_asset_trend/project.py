from __future__ import annotations

import numpy as np
import pandas as pd
from quant_core.evaluation.performance import cumulative_nav, max_drawdown, sharpe_ratio
from quant_core.portfolio.weights import inverse_volatility_weights

CONTRACTS = ("FUT.A", "FUT.B", "FUT.C", "FUT.D")


def prepare_data(raw: pd.DataFrame) -> pd.DataFrame:
    required = {
        "trade_date",
        "instrument_id",
        "open",
        "close",
        "category",
        "eligible",
        "known_at",
    }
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


def generate_targets(
    prepared: pd.DataFrame, *, window: int = 20, risk_budget: float = 0.8
) -> pd.DataFrame:
    panel = prepared.pivot(index="trade_date", columns="instrument_id", values="close").sort_index()
    signal = panel.pct_change(window).fillna(0.0).clip(-1, 1)
    vol = panel.pct_change().rolling(window).std().replace(0, np.nan)
    eligibility = (
        prepared.pivot(index="trade_date", columns="instrument_id", values="eligible")
        .reindex_like(panel)
        .fillna(False)
    )
    sessions = list(panel.index)
    rows = []
    for i, date in enumerate(sessions[:-1]):
        s = signal.loc[date]
        v = vol.loc[date].fillna(vol.loc[:date].median()).fillna(0.01)
        raw = s.where(s > 0.0, 0.0)
        active = raw.index[(raw > 0) & eligibility.loc[date]]
        weights = pd.Series(0.0, index=panel.columns)
        if len(active):
            inv = inverse_volatility_weights(v.loc[active].to_numpy())
            weights.loc[active] = inv * risk_budget
        for symbol in panel.columns:
            rows.append(
                {
                    "decision_at": date,
                    "effective_from": sessions[i + 1],
                    "instrument_id": symbol,
                    "target_weight": float(weights[symbol]),
                }
            )
        rows.append(
            {
                "decision_at": date,
                "effective_from": sessions[i + 1],
                "instrument_id": "CASH.CNY",
                "target_weight": float(1 - weights.sum()),
            }
        )
    return pd.DataFrame(rows)


def run_backtest(
    prepared: pd.DataFrame, targets: pd.DataFrame, *, cost_bps: float = 8.0
) -> pd.DataFrame:
    close = prepared.pivot(index="trade_date", columns="instrument_id", values="close").sort_index()
    open_ = prepared.pivot(index="trade_date", columns="instrument_id", values="open").reindex(
        close.index
    )
    by_date = {
        d: g.set_index("instrument_id")["target_weight"]
        for d, g in targets.groupby("effective_from")
    }
    current = pd.Series({**{s: 0.0 for s in close.columns}, "CASH.CNY": 1.0})
    rows = []
    for date in close.index:
        desired = by_date.get(date, current).reindex(current.index).fillna(0)
        turnover = float((desired - current).abs().sum())
        returns = (close.loc[date] / open_.loc[date] - 1.0).fillna(0.0)
        gross = float(sum(desired[s] * returns[s] for s in close.columns))
        cost = turnover * cost_bps / 10000
        rows.append(
            {
                "trade_date": date,
                "gross_return": gross,
                "turnover": turnover,
                "cost": cost,
                "net_return": gross - cost,
            }
        )
        current = desired
    result = pd.DataFrame(rows).set_index("trade_date")
    result["nav"] = cumulative_nav(result["net_return"])
    return result


def summarize(result: pd.DataFrame) -> dict[str, float | str]:
    return {
        "decision": "CONTINUE" if result["nav"].iloc[-1] > 1 else "STOP",
        "total_return": float(result["nav"].iloc[-1] - 1),
        "sharpe": sharpe_ratio(result["net_return"], periods_per_year=252),
        "max_drawdown": max_drawdown(result["net_return"]),
    }
