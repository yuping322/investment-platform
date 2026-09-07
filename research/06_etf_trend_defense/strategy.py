"""strategy：唯一的"该不该持有"判断——绝对趋势过滤 + 截面相对强度 + 等权
top-N，对应 docs/profit_objectives/06_etf_trend_defense.md 最小策略闭环第
2、3、4 步。

时序动量、截面排名、等权分配都直接调用 quant-core，不重新实现：
`quant_core.indicators.trend.momentum`、`quant_core.factors.cross_section.
cross_rank`、`quant_core.portfolio.equal_weight`。"绝对动量是否达标""相对
强度选前几名"是本文件唯一负责的业务判断——判断只做一次（见
docs/architecture/strategy-project-conventions.md 第 5 节），data.py 不做
选股判断，backtest.py 不重新解释 targets。

理想化 MOC 假设：`decisions`（见 data.py::decision_calendar）用盘前时刻，
只能看到前一交易日收盘为止的数据；当日收盘价决定成交，`effective_from`
因此和决策同一个交易日、但更晚（收盘时刻）——不是"次日执行"，是"今天
决定、今天收盘成交"，跟 templates/account-skeleton 最新版本的假设一致。
"""

from __future__ import annotations

from datetime import datetime, time

import pandas as pd
from quant_core.factors.cross_section import cross_rank
from quant_core.indicators.trend import momentum
from quant_core.portfolio import equal_weight

from data import visible_as_of

EXECUTION_TIME = time(15, 0)


def _momentum_scores(visible: pd.DataFrame, *, lookback_sessions: int) -> dict[str, float]:
    """N 个交易日的动量得分。样本不足的标的直接不参与，不做填充——这是
    本函数的资格判断，不是 quant-core 的职责（quant-core 只负责给定数据后
    算出动量）。
    """
    scores: dict[str, float] = {}
    for instrument_id, group in visible.groupby("instrument_id"):
        ordered = group.sort_values("trade_date")
        if len(ordered) < lookback_sessions + 1:
            continue
        close = pd.Series(ordered["close"].to_numpy(), index=ordered["trade_date"].to_numpy())
        mom = momentum(close, window=lookback_sessions)
        latest = mom.iloc[-1]
        base = close.iloc[-1 - lookback_sessions]
        if pd.isna(latest) or base <= 0:
            continue
        scores[instrument_id] = float(latest / base)
    return scores


def _cross_sectional_rank(scores: dict[str, float]) -> dict[str, float]:
    """单日截面排名：`cross_rank` 要求 (date x instrument) 的宽面板，这里
    用只有一行的面板调用它，让研究项目和 quant-core 的调用约定跟多日调用
    完全一致，不为"只有一天"另开一条路径。
    """
    panel = pd.DataFrame([scores])
    ranked = cross_rank(panel)
    return ranked.iloc[0].dropna().to_dict()


def generate_targets(
    prepared: pd.DataFrame,
    *,
    decisions: list[datetime],
    lookback_sessions: int,
    absolute_trend_threshold: float,
    top_n: int,
) -> pd.DataFrame:
    """返回 TargetWeights：`decision_at, effective_from, instrument_id,
    target_weight`，`(decision_at, instrument_id)` 唯一。

    绝对趋势过滤后幸存者为空时，本次决策不产生任何行——对应 06 号目标的
    现金防守：目标权重之和为 0，不持有任何风险资产。这不是"忘了返回"，
    是显式的"完整目标"（一个空集合也是完整目标，见 strategy-project-
    conventions.md 第 4.2 节）。
    """
    rows: list[dict] = []
    for decision_at in decisions:
        visible = visible_as_of(prepared, decision_at)
        scores = _momentum_scores(visible, lookback_sessions=lookback_sessions)
        survivors = {k: v for k, v in scores.items() if v > absolute_trend_threshold}

        weight_by_instrument: dict[str, float] = {}
        if survivors:
            ranked = _cross_sectional_rank(survivors)
            picked = sorted(ranked, key=lambda s: (-ranked[s], s))[:top_n]
            if picked:
                weights = equal_weight(len(picked))
                weight_by_instrument = dict(zip(picked, weights.tolist(), strict=True))

        effective_from = datetime.combine(decision_at.date(), EXECUTION_TIME, tzinfo=decision_at.tzinfo)
        for instrument_id, weight in weight_by_instrument.items():
            rows.append(
                {
                    "decision_at": decision_at,
                    "effective_from": effective_from,
                    "instrument_id": instrument_id,
                    "target_weight": weight,
                }
            )

    return pd.DataFrame(rows, columns=["decision_at", "effective_from", "instrument_id", "target_weight"])
