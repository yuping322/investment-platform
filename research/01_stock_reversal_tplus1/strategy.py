"""strategy：可用数据 -> 完整目标权重。

只回答一件事：**今天收盘后，明天开盘该持有哪些票、各多少权重**。
不读文件、不判断可不可成交、不算成本——那些分别是 data 和 backtest 的
唯一职责（strategy-project-conventions.md 第 3、5 节）。

收益机制（docs/profit_objectives/01_stock_low_turnover_mean_reversion.md）：

- H1：价格相对冻结窗口均线的**负偏离**在未来 1-5 日有修复收益。
  偏离 = close / MA(close, ma_window) - 1，再做截面标准化，只取足够负的一端。
- 候选池（目标文档第 6 节第 1 步）：排除 ST / 退市风险警示的标的。`is_st`
  是逐日的点时事实（由 data 给出），不是"事后知道它退市了"——用退市日期
  反过来筛票就是未来数据。被 ST 之后不再新建仓，已有仓位由固定持有期
  自然到期；真正退市那天由 backtest 按回收率了结。
- H2：**低换手**状态对该反转有独立增量。低换手在这里只作**资格**
  （截面换手率排名进入前 `turnover_eligibility_quantile`），不与偏离分数混成
  一个复合打分——目标文档第 6 节要求"低换手只作资格或条件变量"，
  混进打分就无法单独消融它。

建仓方式是重叠分批：每个交易日选出至多 `n_holdings` 只，持有
`holding_sessions` 个交易日，因此同时在场 `holding_sessions` 批，单票目标
权重固定为 `1 / (n_holdings * holding_sessions)`。合格标的不足时权重之和小于
1，差额是现金——这不是一个额外分支，是"目标权重之和可以小于 1"这个既有
语义的自然结果（conventions 4.2）。

时点：决策用**截至 T 日收盘**的数据，最早在 **T+1 开盘**成交
（`effective_from`）。目标 01 第 13 节把开盘/VWAP/尾盘列为待冻结决策，本轮
冻结为次日开盘，理由写在 README。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time

import pandas as pd
from quant_core.factors.cross_section import cross_rank, cross_zscore
from quant_core.indicators.moving import ma
from quant_core.signals.holding import hold_signal
from quant_core.signals.ranking import top_k_signal
from quant_core.signals.threshold import threshold_signal

from data import CST, PreparedData, panel


@dataclass(frozen=True)
class TargetWeights:
    """`(decision_at, instrument_id)` 唯一的完整目标权重表，外加一张诊断表。

    诊断表只用于阅读和证伪（偏离分数、换手排名、是否合格），回测**不读**
    它——conventions 4.2：回测只能读目标权重，不得依据诊断列再次选股。
    """

    targets: pd.DataFrame
    diagnostics: pd.DataFrame


def _deviation_zscore(close: pd.DataFrame, *, window: int) -> pd.DataFrame:
    """截面标准化后的均线负偏离。

    先逐票算时序偏离（core 的 `ma` 是逐列的时序算子），再逐日做截面
    z-score（core 的 `cross_zscore` 是逐行的截面算子）。两步都在 core 里，
    本项目不重写任何一步。
    """
    moving_average = close.apply(lambda column: ma(column, window=window))
    deviation = close / moving_average - 1.0
    return cross_zscore(deviation)


def _not_st(bars: pd.DataFrame) -> pd.DataFrame:
    """点时的 ST 标记面板：True = 当天不是 ST，可以进候选池。"""
    flags = bars.pivot(index="trade_date", columns="instrument_id", values="is_st")
    flags.index = pd.DatetimeIndex(pd.to_datetime(flags.index))
    return ~flags.sort_index().fillna(False).astype(bool)


def _low_turnover_eligible(turnover: pd.DataFrame, *, quantile: float) -> pd.DataFrame:
    """换手率截面排名进入低的一端 -> 合格。

    `cross_rank` 返回 [0, 1] 的截面分位（1 = 最高换手），所以"低换手"是
    排名 <= quantile。当天只有一只有效观测时分位无意义，core 会给出 NaN，
    这里按"不合格"处理：资格不明时不建仓，比默认合格安全。
    """
    return cross_rank(turnover) <= quantile


def generate_targets(prepared: PreparedData, *, parameters: dict) -> TargetWeights:
    """从可用数据产出每个决策时点的完整目标权重。"""
    window = parameters["ma_window"]
    floor = parameters["deviation_zscore_floor"]
    n_holdings = parameters["n_holdings"]
    holding_sessions = parameters["holding_sessions"]
    max_weight = parameters["max_weight_per_name"]

    close = panel(prepared.bars, "close")
    turnover = panel(prepared.bars, "turnover_rate")

    scores = _deviation_zscore(close, window=window)
    eligible = _low_turnover_eligible(
        turnover, quantile=parameters["turnover_eligibility_quantile"]
    ) & _not_st(prepared.bars)

    # 每天：先按阈值筛出"足够负偏离"的候选（threshold_signal 给出方向，
    # -1 = 低于下界），再在候选里取最负的 n_holdings 只。两步分开，是因为
    # 阈值和只数是两个独立的证伪对象——只用 top-k 会在没有真实负偏离的
    # 日子里照样买满。
    entries = pd.DataFrame(False, index=close.index, columns=close.columns)
    for session, row in scores.iterrows():
        direction = threshold_signal(row, lower=floor)
        candidates = row.where((direction == -1.0) & eligible.loc[session])
        if candidates.notna().sum() == 0:
            continue
        entries.loc[session] = top_k_signal(candidates, n_holdings, long=False)

    # 固定持有期：core 的 hold_signal 把稀疏的进场事件展开成"当前是否持有"
    # 的状态序列。已持有时再次入选是 no-op（不重置倒计时），这条约定由
    # core 的文档确定，本项目不另写一遍持有期状态机。
    held = entries.apply(lambda column: hold_signal(column, periods=holding_sessions))

    slot_weight = min(1.0 / (n_holdings * holding_sessions), max_weight)
    weights = held.astype(float) * slot_weight

    sessions = list(prepared.sessions)
    position = {session: index for index, session in enumerate(sessions)}
    records: list[dict] = []
    diagnostics: list[dict] = []
    for session, row in weights.iterrows():
        trade_day = session.date()
        index = position[trade_day]
        if index + 1 >= len(sessions):
            continue  # 最后一个交易日的决策没有可成交的下一个交易日
        decision_at = datetime.combine(trade_day, time(16, 0), tzinfo=CST)
        effective_from = datetime.combine(sessions[index + 1], time(9, 30), tzinfo=CST)
        for instrument_id, weight in row.items():
            records.append(
                {
                    "decision_at": decision_at,
                    "effective_from": effective_from,
                    "instrument_id": instrument_id,
                    "target_weight": float(weight),
                }
            )
            diagnostics.append(
                {
                    "decision_at": decision_at,
                    "instrument_id": instrument_id,
                    "deviation_zscore": float(scores.loc[session, instrument_id]),
                    "low_turnover_eligible": bool(eligible.loc[session, instrument_id]),
                    "entered": bool(entries.loc[session, instrument_id]),
                }
            )

    targets = pd.DataFrame.from_records(records)
    if targets.duplicated(["decision_at", "instrument_id"]).any():
        raise ValueError("(decision_at, instrument_id) 不唯一")
    if (targets["effective_from"] <= targets["decision_at"]).any():
        raise ValueError("effective_from 必须晚于 decision_at")
    return TargetWeights(targets=targets, diagnostics=pd.DataFrame.from_records(diagnostics))


def target_panel(targets: pd.DataFrame, sessions: list[date]) -> pd.DataFrame:
    """把目标长表转成按**成交日**索引的 (trade_date x instrument_id) 面板。

    索引用 `effective_from` 的交易日而不是 `decision_at` 的：回测按成交日
    推进，用决策日索引会把 T+1 的时间差藏进下游的一次 shift 里，
    而那正是这份研究要显式对待的东西。
    """
    frame = targets.copy()
    frame["effective_date"] = frame["effective_from"].dt.date
    wide = frame.pivot(index="effective_date", columns="instrument_id", values="target_weight")
    wide.index = pd.DatetimeIndex(pd.to_datetime(wide.index))
    return wide.reindex(pd.DatetimeIndex(pd.to_datetime(sessions))).fillna(0.0)


def decision_calendar(sessions: list[date]) -> list[datetime]:
    """每个交易日收盘后的决策时点。"""
    return [datetime.combine(session, time(16, 0), tzinfo=CST) for session in sessions]
