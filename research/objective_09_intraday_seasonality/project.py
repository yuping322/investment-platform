from __future__ import annotations

import pandas as pd
from quant_core.evaluation.performance import cumulative_nav, max_drawdown, sharpe_ratio


def prepare_data(raw: pd.DataFrame) -> pd.DataFrame:
    required = {
        "session",
        "timestamp",
        "bar",
        "instrument_id",
        "open",
        "close",
        "amount",
    }
    if missing := required.difference(raw.columns):
        raise ValueError(f"missing columns: {sorted(missing)}")
    frame = raw.copy()
    frame["session"] = pd.to_datetime(frame["session"]).dt.normalize()
    frame["timestamp"] = pd.to_datetime(frame["timestamp"])
    if frame["timestamp"].dt.tz is None:
        frame["timestamp"] = frame["timestamp"].dt.tz_localize("Asia/Shanghai")
    if frame.duplicated(["session", "instrument_id", "bar"]).any():
        raise ValueError("duplicate intraday bars")
    return frame.sort_values(["timestamp", "instrument_id"]).reset_index(drop=True)


def generate_targets(
    prepared: pd.DataFrame, *, entry_bar: int = 2, exit_bar: int = 5
) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    symbols = sorted(prepared["instrument_id"].unique())
    bars = (
        prepared[["session", "timestamp", "bar"]]
        .drop_duplicates()
        .sort_values(["session", "timestamp"])
        .reset_index(drop=True)
    )
    available = prepared.groupby("timestamp")["instrument_id"].agg(set)
    for position, row in enumerate(bars.iloc[:-1].itertuples(index=False)):
        next_row = bars.iloc[position + 1]
        if next_row["session"] != row.session:
            continue
        next_timestamp = next_row["timestamp"]
        tradable = sorted(available[row.timestamp] & available[next_timestamp])
        target = 1.0 / len(tradable) if entry_bar <= row.bar < exit_bar and tradable else 0.0
        for symbol in symbols:
            rows.append(
                {
                    "decision_at": row.timestamp,
                    "effective_from": next_timestamp,
                    "instrument_id": symbol,
                    "target_weight": target if symbol in tradable else 0.0,
                }
            )
        rows.append(
            {
                "decision_at": row.timestamp,
                "effective_from": next_timestamp,
                "instrument_id": "CASH.CNY",
                "target_weight": 1 - target * len(tradable),
            }
        )
    return pd.DataFrame(rows)


def run_backtest(
    prepared: pd.DataFrame, targets: pd.DataFrame, *, cost_bps: float = 2.0
) -> pd.DataFrame:
    prices = prepared.pivot(index="timestamp", columns="instrument_id", values="close")
    opens = prepared.pivot(index="timestamp", columns="instrument_id", values="open").reindex(
        prices.index
    )
    by_date = {
        d: g.set_index("instrument_id")["target_weight"]
        for d, g in targets.groupby("effective_from")
    }
    current = pd.Series(
        {**{symbol: 0.0 for symbol in prices.columns}, "CASH.CNY": 1.0}
    )
    rows = []
    for ts in prices.index:
        desired = by_date.get(ts, current).reindex(current.index).fillna(0)
        turnover = float((desired - current).abs().sum())
        returns = (prices.loc[ts] / opens.loc[ts] - 1).fillna(0.0)
        gross = float(sum(desired[symbol] * returns[symbol] for symbol in prices.columns))
        cost = turnover * cost_bps / 10000
        rows.append(
            {
                "timestamp": ts,
                "gross_return": gross,
                "turnover": turnover,
                "cost": cost,
                "net_return": gross - cost,
            }
        )
        current = desired
    result = pd.DataFrame(rows).set_index("timestamp")
    result["nav"] = cumulative_nav(result["net_return"])
    return result


def summarize(result: pd.DataFrame) -> dict[str, float | str]:
    bars_per_session = 48
    return {
        "decision": "CONTINUE" if result["nav"].iloc[-1] > 1 else "STOP",
        "total_return": float(result["nav"].iloc[-1] - 1),
        "sharpe": sharpe_ratio(result["net_return"], periods_per_year=252 * bars_per_session),
        "max_drawdown": max_drawdown(result["net_return"]),
    }
