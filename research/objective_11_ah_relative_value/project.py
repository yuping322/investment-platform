from __future__ import annotations

import pandas as pd
from quant_core.evaluation.performance import cumulative_nav, max_drawdown, sharpe_ratio


def prepare_data(raw: pd.DataFrame) -> pd.DataFrame:
    required = {
        "trade_date",
        "pair",
        "a_instrument_id",
        "h_instrument_id",
        "a_open",
        "a_close",
        "h_open",
        "h_close",
        "fx_open",
        "fx_close",
        "fx_buy",
        "fx_sell",
        "a_session",
        "h_session",
        "joint_session",
        "a_cash_dividend_cny",
        "a_share_factor",
        "h_cash_dividend_hkd",
        "h_share_factor",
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
    if frame.duplicated(["trade_date", "pair"]).any():
        raise ValueError("duplicate A/H pair observations")
    frame["h_open_cny"] = frame["h_open"] * frame["fx_open"]
    frame["h_close_cny"] = frame["h_close"] * frame["fx_close"]
    frame["spread"] = frame["a_close"] / frame["h_close_cny"] - 1
    return frame.sort_values(["trade_date", "pair"]).reset_index(drop=True)


def generate_targets(
    prepared: pd.DataFrame, *, window: int = 20, threshold: float = 0.02
) -> pd.DataFrame:
    pair_signals: dict[str, dict[pd.Timestamp, tuple[float, float]]] = {}
    pair_ids: dict[str, tuple[str, str]] = {}
    for pair, group in prepared.groupby("pair", sort=True):
        group = group.set_index("trade_date").sort_index()
        mean = group["spread"].rolling(window).mean()
        std = group["spread"].rolling(window).std()
        z = (group["spread"] - mean) / std
        dates = list(group.index[group["joint_session"]])
        pair_ids[pair] = (
            str(group["a_instrument_id"].iloc[0]),
            str(group["h_instrument_id"].iloc[0]),
        )
        pair_signals[pair] = {}
        for date in dates[:-1]:
            if pd.isna(z.loc[date]) or abs(group.loc[date, "spread"] - mean.loc[date]) < threshold:
                pair_signals[pair][date] = (0.0, 0.0)
            elif z.loc[date] > 0:
                pair_signals[pair][date] = (0.0, 0.2)
            else:
                pair_signals[pair][date] = (0.2, 0.0)
    rows = []
    all_dates = sorted(prepared.loc[prepared["joint_session"], "trade_date"].unique())
    for i, date in enumerate(all_dates[:-1]):
        for pair in sorted(pair_signals):
            a_weight, h_weight = pair_signals[pair].get(date, (0.0, 0.0))
            a_id, h_id = pair_ids[pair]
            rows.extend(
                [
                    {
                        "decision_at": date,
                        "effective_from": all_dates[i + 1],
                        "instrument_id": a_id,
                        "target_weight": a_weight,
                    },
                    {
                        "decision_at": date,
                        "effective_from": all_dates[i + 1],
                        "instrument_id": h_id,
                        "target_weight": h_weight,
                    },
                ]
            )
        invested = sum(float(row["target_weight"]) for row in rows if row["decision_at"] == date)
        rows.append(
            {
                "decision_at": date,
                "effective_from": all_dates[i + 1],
                "instrument_id": "CASH.CNY",
                "target_weight": 1.0 - invested,
            }
        )
    return pd.DataFrame(rows)


def run_backtest(
    prepared: pd.DataFrame,
    targets: pd.DataFrame,
    *,
    a_cost_bps: float = 8.0,
    h_cost_bps: float = 20.0,
    include_fx_spread: bool = True,
) -> pd.DataFrame:
    legs: list[pd.DataFrame] = []
    for _, pair in prepared.groupby("pair", sort=True):
        pair = pair.sort_values("trade_date").copy()
        previous_a = pair["a_close"].shift(1)
        previous_h_cny = (pair["h_close"] * pair["fx_close"]).shift(1)
        a_overnight = (
            (pair["a_open"] * pair["a_share_factor"] + pair["a_cash_dividend_cny"])
            / previous_a
            - 1
        ).where(pair["a_session"], 0.0)
        a_intraday = (pair["a_close"] / pair["a_open"] - 1).where(pair["a_session"], 0.0)
        h_open_total = (
            pair["h_open"] * pair["h_share_factor"] + pair["h_cash_dividend_hkd"]
        ) * pair["fx_open"]
        h_overnight = (h_open_total / previous_h_cny - 1).where(
            pair["h_session"], pair["fx_close"] / pair["fx_close"].shift(1) - 1
        )
        h_intraday = (
            pair["h_close"] * pair["fx_close"] / (pair["h_open"] * pair["fx_open"]) - 1
        ).where(pair["h_session"], pair["fx_close"] / pair["fx_open"] - 1)
        legs.extend(
            [
                pd.DataFrame(
                    {
                        "trade_date": pair["trade_date"],
                        "instrument_id": pair["a_instrument_id"],
                        "overnight_return": a_overnight.fillna(0),
                        "intraday_return": a_intraday.fillna(0),
                    }
                ),
                pd.DataFrame(
                    {
                        "trade_date": pair["trade_date"],
                        "instrument_id": pair["h_instrument_id"],
                        "overnight_return": h_overnight.fillna(0),
                        "intraday_return": h_intraday.fillna(0),
                    }
                ),
            ]
        )
    leg_frame = pd.concat(legs, ignore_index=True).drop_duplicates(
        ["trade_date", "instrument_id"]
    )
    overnight = leg_frame.pivot(
        index="trade_date", columns="instrument_id", values="overnight_return"
    ).fillna(0)
    intraday = leg_frame.pivot(
        index="trade_date", columns="instrument_id", values="intraday_return"
    ).reindex(overnight.index).fillna(0)
    by_date = {
        d: g.set_index("instrument_id")["target_weight"]
        for d, g in targets.groupby("effective_from")
    }
    fx_quotes = prepared.drop_duplicates("trade_date").set_index("trade_date")[["fx_buy", "fx_sell"]]
    current = pd.Series({**{symbol: 0.0 for symbol in overnight.columns}, "CASH.CNY": 1.0})
    rows = []
    for date in overnight.index:
        desired = by_date.get(date, current).reindex(current.index).fillna(0)
        change = (desired - current).abs()
        a_turnover = float(change[[s for s in overnight.columns if s.endswith((".SH", ".SZ"))]].sum())
        h_turnover = float(change[[s for s in overnight.columns if s.endswith(".HK")]].sum())
        turnover = float(change.sum())
        a_cost = a_turnover * a_cost_bps / 10000
        h_cost = h_turnover * h_cost_bps / 10000
        fx_mid = float(fx_quotes.loc[date].mean())
        fx_half_spread = float(
            (fx_quotes.loc[date, "fx_sell"] - fx_quotes.loc[date, "fx_buy"]) / (2 * fx_mid)
        )
        fx_cost = h_turnover * fx_half_spread if include_fx_spread else 0.0
        cost = a_cost + h_cost + fx_cost
        gross = float(
            sum(current[s] * overnight.loc[date, s] for s in overnight.columns)
            + sum(desired[s] * intraday.loc[date, s] for s in intraday.columns)
        )
        rows.append(
            {
                "trade_date": date,
                "gross_return": gross,
                "turnover": turnover,
                "a_trading_cost": a_cost,
                "h_trading_cost": h_cost,
                "fx_conversion_cost": fx_cost,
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
