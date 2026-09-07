"""backtest：执行时点、换手、成本、收益、净值——不重新解释策略。targets
里没有的标的就是不持有，backtest 不再问"要不要持有这个标的"（判断只做
一次，见 docs/architecture/strategy-project-conventions.md 第 5 节）。

换手成本调用 quant_core.execution.cost.turnover_cost（固定费用 + Almgren-
Chriss 冲击，一次调用返回整次调仓的 bps 成本），不在这里重新实现滑点或
冲击公式。

理想化 MOC 假设（跟 strategy.py 一致）：某个交易日如果是决策日，当天的
换仓在收盘时刻发生——当天的毛收益仍然按"调仓前"的权重计算（仓位从
前一天收盘持有到今天收盘，换仓发生在今天收盘的那一刻，还没来得及贡献
今天的收益），成本在当天从净值里扣除，新权重从下一个交易日开始计入收益。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

import pandas as pd
from quant_core.execution.cost import turnover_cost

from data import visible_as_of


@dataclass(frozen=True)
class BacktestResult:
    daily: pd.DataFrame  # trade_date, gross_return, turnover, cost, net_return, nav
    rebalances: pd.DataFrame  # 审计表：每次调仓的时点、成本分解、换手


def _adv_and_vol(
    prepared: pd.DataFrame,
    decision_at: datetime,
    instruments: list[str],
    *,
    adv_window: int,
    vol_window: int,
) -> tuple[pd.Series, pd.Series]:
    """决策时点可见的 ADV（近 adv_window 日平均成交额）与波动率（近
    vol_window 日收益标准差）——只用 `visible_as_of` 给出的历史，不看
    决策时点之后才发布的数据，即使换手实际发生在同一天收盘。
    """
    visible = visible_as_of(prepared, decision_at)
    adv: dict[str, float] = {}
    vol: dict[str, float] = {}
    for instrument_id in instruments:
        rows = visible[visible["instrument_id"] == instrument_id].sort_values("trade_date")
        if len(rows) >= adv_window:
            adv[instrument_id] = float(rows["amount"].tail(adv_window).mean())
        if len(rows) >= vol_window + 1:
            returns = rows["close"].pct_change().dropna().tail(vol_window)
            if len(returns) == vol_window:
                vol[instrument_id] = float(returns.std())
    return pd.Series(adv, dtype=float), pd.Series(vol, dtype=float)


def run_backtest(
    targets: pd.DataFrame,
    prepared: pd.DataFrame,
    sessions: list[date],
    *,
    decisions: list[datetime],
    initial_aum: float,
    commission_bps: float,
    stamp_duty_bps: float,
    adv_window: int,
    vol_window: int,
) -> BacktestResult:
    close_wide = prepared.pivot(index="trade_date", columns="instrument_id", values="close").sort_index()

    # decision_at -> 目标权重（可能是空 Series：现金防守）
    by_decision = {
        decision_at: targets[targets["decision_at"] == decision_at].set_index("instrument_id")[
            "target_weight"
        ]
        for decision_at in decisions
    }
    decision_sessions = {decision_at.date(): decision_at for decision_at in decisions}

    current_weights = pd.Series(dtype=float)
    nav = initial_aum
    daily_rows: list[dict] = []
    rebalance_rows: list[dict] = []

    for i, session in enumerate(sessions):
        nav_before = nav
        if i == 0:
            gross_return = 0.0
        else:
            prev_session = sessions[i - 1]
            rets = (close_wide.loc[session] / close_wide.loc[prev_session] - 1).fillna(0.0)
            gross_return = float(sum(current_weights.get(sym, 0.0) * rets.get(sym, 0.0) for sym in current_weights.index))

        nav_after_return = nav_before * (1.0 + gross_return)

        turnover = 0.0
        cost_bps = 0.0
        if session in decision_sessions:
            decision_at = decision_sessions[session]
            new_weights = by_decision[decision_at]
            instruments = sorted(set(current_weights.index) | set(new_weights.index))
            adv, vol = _adv_and_vol(
                prepared, decision_at, instruments, adv_window=adv_window, vol_window=vol_window
            )
            turnover = float(
                sum(abs(new_weights.get(s, 0.0) - current_weights.get(s, 0.0)) for s in instruments) / 2.0
            )
            if turnover > 0:
                cost_bps = turnover_cost(
                    current_weights,
                    new_weights,
                    close_wide.loc[session],
                    adv,
                    vol,
                    nav_after_return,
                    commission_bps=commission_bps,
                    stamp_duty_bps=stamp_duty_bps,
                )
            rebalance_rows.append(
                {
                    "decision_at": decision_at,
                    "effective_from": session,
                    "turnover": turnover,
                    "cost_bps": cost_bps,
                    "weights_before": current_weights.to_dict(),
                    "weights_after": new_weights.to_dict(),
                }
            )
            current_weights = new_weights

        cost_fraction = cost_bps / 10000.0
        nav = nav_after_return * (1.0 - cost_fraction)
        net_return = nav / nav_before - 1.0

        daily_rows.append(
            {
                "trade_date": session,
                "gross_return": gross_return,
                "turnover": turnover,
                "cost": cost_fraction,
                "net_return": net_return,
                "nav": nav,
            }
        )

    daily = pd.DataFrame(daily_rows)
    rebalances = pd.DataFrame(rebalance_rows)
    return BacktestResult(daily=daily, rebalances=rebalances)
