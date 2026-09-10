from __future__ import annotations

import pandas as pd
from quant_core.evaluation.performance import cumulative_nav, max_drawdown, sharpe_ratio


def prepare_data(raw: pd.DataFrame) -> pd.DataFrame:
    required = {
        "trade_date",
        "option_id",
        "contract_month",
        "call_put",
        "strike",
        "list_date",
        "expiry",
        "days_to_expiry",
        "multiplier",
        "open",
        "close",
        "pre_settle",
        "settle",
        "volume",
        "open_interest",
        "bid",
        "ask",
        "bid_size",
        "ask_size",
        "quote_observed_at",
        "has_executable_quote",
        "spot",
        "rate_date",
        "curve_3m",
        "curve_6m",
        "curve_1y",
        "rate_tenor",
        "risk_free_rate",
        "implied_vol",
        "realized_vol",
        "exchange_delta",
        "delta",
        "gamma",
        "vega",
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
    if (frame[["open", "close", "pre_settle", "settle", "spot"]] <= 0).any().any() or (
        frame["volume"] < 0
    ).any():
        raise ValueError("invalid option market observation")
    quoted = frame["has_executable_quote"]
    if (frame.loc[quoted, "ask"] <= frame.loc[quoted, "bid"]).any():
        raise ValueError("executable option quote must have ask above bid")
    quote_time = pd.to_datetime(frame["quote_observed_at"], utc=True).dt.tz_convert(
        "Asia/Shanghai"
    )
    quote_minute = quote_time.dt.hour * 60 + quote_time.dt.minute
    quote_during_session = quote_minute.between(9 * 60 + 30, 11 * 60 + 30) | quote_minute.between(
        13 * 60, 15 * 60
    )
    valid_quote_time = (
        quote_time.dt.tz_localize(None).dt.normalize().eq(frame["trade_date"])
        & quote_during_session.fillna(False)
    )
    if (quoted & ~valid_quote_time).any():
        raise ValueError("executable option quote must be observed during its trade session")
    if frame.duplicated(["trade_date", "option_id"]).any():
        raise ValueError("duplicate option-chain observation")
    return frame.sort_values(["trade_date", "option_id"]).reset_index(drop=True)


def generate_targets(prepared: pd.DataFrame, *, threshold: float = 0.02) -> pd.DataFrame:
    frame = prepared.copy()
    frame["edge"] = frame["implied_vol"] - frame["realized_vol"]
    dates = sorted(frame["trade_date"].unique())
    all_options = sorted(frame["option_id"].unique())
    rows: list[dict[str, object]] = []
    for index, date in enumerate(dates[:-1]):
        chain = frame[frame["trade_date"] == date]
        liquid = chain[
            chain["days_to_expiry"].between(21, 90)
            & chain["volume"].gt(0)
            & chain["open_interest"].gt(0)
            & chain["edge"].lt(-threshold)
        ].copy()
        liquid["moneyness"] = (liquid["strike"] / liquid["spot"] - 1).abs()
        chosen = (
            liquid.sort_values(["call_put", "moneyness", "open_interest"], ascending=[True, True, False])
            .groupby("call_put", sort=False)
            .head(1)
        )
        weights = {str(option_id): 0.125 for option_id in chosen["option_id"]}
        for option_id in all_options:
            rows.append(
                {
                    "decision_at": date,
                    "effective_from": dates[index + 1],
                    "instrument_id": option_id,
                    "target_weight": weights.get(option_id, 0.0),
                }
            )
        rows.append(
            {
                "decision_at": date,
                "effective_from": dates[index + 1],
                "instrument_id": "CASH.CNY",
                "target_weight": 1 - sum(weights.values()),
            }
        )
    return pd.DataFrame(rows)


def run_backtest(
    prepared: pd.DataFrame,
    targets: pd.DataFrame,
    *,
    quote_cost_scale: float = 1.0,
) -> pd.DataFrame:
    if quote_cost_scale < 0:
        raise ValueError("quote_cost_scale must be non-negative")
    settlements = prepared.pivot(index="trade_date", columns="option_id", values="settle")
    pre_settlements = prepared.pivot(
        index="trade_date", columns="option_id", values="pre_settle"
    ).reindex(settlements.index)
    bids = prepared.pivot(index="trade_date", columns="option_id", values="bid").reindex(
        settlements.index
    )
    asks = prepared.pivot(index="trade_date", columns="option_id", values="ask").reindex(
        settlements.index
    )
    executable = prepared.pivot(
        index="trade_date", columns="option_id", values="has_executable_quote"
    ).reindex(settlements.index).fillna(False)
    by_date = {
        d: g.set_index("instrument_id")["target_weight"]
        for d, g in targets.groupby("effective_from")
    }
    current = pd.Series({**{option_id: 0.0 for option_id in settlements.columns}, "CASH.CNY": 1.0})
    rows = []
    for date in settlements.index:
        desired = by_date.get(date, current).reindex(current.index).fillna(0)
        changes = desired.drop("CASH.CNY") - current.drop("CASH.CNY")
        traded = changes[changes.abs() > 1e-12]
        if not traded.empty:
            missing_quotes = [
                option_id
                for option_id in traded.index
                if pd.isna(bids.loc[date, option_id])
                or pd.isna(asks.loc[date, option_id])
                or bids.loc[date, option_id] <= 0
                or asks.loc[date, option_id] <= bids.loc[date, option_id]
                or not bool(executable.loc[date, option_id])
            ]
            if missing_quotes:
                raise ValueError(
                    f"historical bid/ask unavailable for {date.date()}: {missing_quotes[:3]}"
                )
        turnover = float((desired - current).abs().sum())
        daily_return = (settlements.loc[date] / pre_settlements.loc[date] - 1).fillna(0)
        gross = float(sum(desired[option_id] * daily_return[option_id] for option_id in settlements.columns))
        cost = 0.0
        for option_id, change in traded.items():
            bid = float(bids.loc[date, option_id])
            ask = float(asks.loc[date, option_id])
            midpoint = (bid + ask) / 2
            half_spread = (ask - midpoint) / midpoint if change > 0 else (midpoint - bid) / midpoint
            cost += abs(float(change)) * half_spread * quote_cost_scale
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
