from __future__ import annotations

import pandas as pd
from quant_core.evaluation.performance import cumulative_nav, max_drawdown, sharpe_ratio


def prepare_data(raw: pd.DataFrame) -> pd.DataFrame:
    required = {
        "trade_date",
        "instrument_id",
        "open",
        "close",
        "nav",
        "nav_known_at",
        "redemption_available",
    }
    if missing := required.difference(raw.columns):
        raise ValueError(f"missing columns: {sorted(missing)}")
    frame = raw.copy()
    frame["trade_date"] = pd.to_datetime(frame["trade_date"]).dt.normalize()
    frame["nav_known_at"] = pd.to_datetime(frame["nav_known_at"])
    if frame["nav_known_at"].dt.tz is None:
        frame["nav_known_at"] = frame["nav_known_at"].dt.tz_localize("Asia/Shanghai")
    if (
        frame["nav_known_at"].dt.tz_convert("Asia/Shanghai").dt.normalize()
        > frame["trade_date"].dt.tz_localize("Asia/Shanghai")
    ).any():
        raise ValueError("NAV is not available by the decision date")
    if frame["instrument_id"].nunique() != 1:
        raise ValueError("fund-discount project expects one dynamically selected ETF")
    return frame.sort_values("trade_date").reset_index(drop=True)


def generate_targets(prepared: pd.DataFrame, *, discount_threshold: float = -0.01) -> pd.DataFrame:
    rows = []
    dates = list(prepared.trade_date)
    instrument_id = str(prepared["instrument_id"].iloc[0])
    for i, row in prepared.iloc[:-1].iterrows():
        discount = row["close"] / row["nav"] - 1
        weight = 1.0 if discount <= discount_threshold and row["redemption_available"] else 0.0
        rows.extend(
            [
                {
                    "decision_at": row.trade_date,
                    "effective_from": dates[i + 1],
                    "instrument_id": instrument_id,
                    "target_weight": weight,
                },
                {
                    "decision_at": row.trade_date,
                    "effective_from": dates[i + 1],
                    "instrument_id": "CASH.CNY",
                    "target_weight": 1 - weight,
                },
            ]
        )
    return pd.DataFrame(rows)


def run_backtest(
    prepared: pd.DataFrame, targets: pd.DataFrame, *, cost_bps: float = 10.0
) -> pd.DataFrame:
    frame = prepared.set_index("trade_date")
    by_date = {
        d: g.set_index("instrument_id")["target_weight"]
        for d, g in targets.groupby("effective_from")
    }
    instrument_id = str(prepared["instrument_id"].iloc[0])
    current = pd.Series({instrument_id: 0.0, "CASH.CNY": 1.0})
    rows = []
    for date, row in frame.iterrows():
        desired = by_date.get(date, current).reindex(current.index).fillna(0)
        turnover = float((desired - current).abs().sum())
        gross = float(desired[instrument_id] * (row["close"] / row["open"] - 1))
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
