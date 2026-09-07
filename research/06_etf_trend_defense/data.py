"""data：原始行情生成、PIT 契约校验、决策时点可见性判断。

时间可用性只在这里判断一次（见
docs/architecture/strategy-project-conventions.md 第 5 节"判断只做一次"）——
strategy.py 和 backtest.py 都通过 `visible_as_of()` 取数，不重复实现"这行
数据能不能看"这件事。

本仓库不接真实数据源（历史约定，见 AGENTS.md），raw bars 由确定性合成生成器
产出。三段 regime（权益上涨 → 权益下跌/黄金对冲 → 走平）覆盖
docs/profit_objectives/06_etf_trend_defense.md 的 H1（绝对趋势降回撤）、H2
（跨资产相对强度）要用到的两种市场状态，外加一段无趋势的走平段，用来验证
"没有趋势时该做什么"这件事也被真的走过一遍。
"""

from __future__ import annotations

import random
from datetime import date, datetime, time, timedelta, timezone

import pandas as pd

CST = timezone(timedelta(hours=8))

REQUIRED_COLUMNS = (
    "trade_date",
    "instrument_id",
    "known_at",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "amount",
)


def sessions_between(start: date, end: date) -> list[date]:
    """交易日历。合成数据用"跳过周末"近似；真实项目换成交易所日历。"""
    out, cur = [], start
    while cur <= end:
        if cur.weekday() < 5:
            out.append(cur)
        cur += timedelta(days=1)
    return out


# 固定的绝对交易日阈值，不是样本总长度的分数——如果按分数算（比如
# n_sessions // 3），延长样本结束日期会往回改变早期交易日落在哪个阶段，
# 也就改变了它们的收盘价，等于合成数据生成器自己制造了一种"未来数据
# 改变历史"的假象（本项目 tests/test_no_lookahead.py 就是靠这个撞见的）。
# 用固定阈值，同一个 session_idx 永远落在同一个阶段，跟样本多长无关。
_PHASE1_END_SESSION = 300
_PHASE2_END_SESSION = 600


def _regime_drift(asset_class: str, session_idx: int) -> float:
    """三段式日漂移率：权益上涨 → 权益下跌/黄金对冲 → 走平。

    数值是刻意设计的合成场景参数，不是任何市场的真实统计量——目的是让
    "绝对趋势该不该把权益踢出去""黄金该不该在权益下跌段被选中"这两件事
    在回测里真的发生过，不是让读者相信这是收益预测。
    """
    phase = (
        "up"
        if session_idx < _PHASE1_END_SESSION
        else "down"
        if session_idx < _PHASE2_END_SESSION
        else "flat"
    )
    drift = {
        ("equity", "up"): 0.0012,
        ("equity", "down"): -0.0018,
        ("equity", "flat"): 0.0002,
        ("bond", "up"): 0.0002,
        ("bond", "down"): 0.0003,
        ("bond", "flat"): 0.0002,
        ("gold", "up"): 0.0000,
        ("gold", "down"): 0.0012,
        ("gold", "flat"): -0.0002,
    }
    return drift[(asset_class, phase)]


def _regime_vol(asset_class: str) -> float:
    return {"equity": 0.014, "bond": 0.003, "gold": 0.009}[asset_class]


def generate_synthetic_raw_bars(
    universe: list[dict[str, str]], sessions: list[date], *, seed: int
) -> pd.DataFrame:
    """`universe`：`[{"instrument_id": ..., "asset_class": ...}, ...]`。

    收盘后同日 18:00 发布（`known_at`）。`open == high == low == close`——
    本项目只用日线收盘价驱动信号和回测，不虚构日内结构；这是本项目对
    "PreparedData 标准字段"契约的一个显式简化，不是缺陷。
    """
    rng = random.Random(seed)
    prices = {u["instrument_id"]: 10.0 + i for i, u in enumerate(universe)}
    rows = []
    for idx, session in enumerate(sessions):
        for u in universe:
            instrument_id, asset_class = u["instrument_id"], u["asset_class"]
            prev = prices[instrument_id]
            drift = _regime_drift(asset_class, idx)
            vol = _regime_vol(asset_class)
            close = round(max(1.0, prev * (1.0 + rng.gauss(drift, vol))), 4)
            volume = round(rng.uniform(1e6, 5e6), 0)
            prices[instrument_id] = close
            rows.append(
                {
                    "trade_date": session,
                    "instrument_id": instrument_id,
                    "known_at": datetime.combine(session, time(18, 0), tzinfo=CST),
                    "open": close,
                    "high": close,
                    "low": close,
                    "close": close,
                    "volume": volume,
                    "amount": close * volume,
                }
            )
    return pd.DataFrame(rows)


def prepare_data(raw_data: pd.DataFrame, *, decisions: list[datetime]) -> pd.DataFrame:
    """校验契约、排序，返回 PreparedData。

    PIT 截断本身不在这里做——每个决策时点需要的可见切片由 `visible_as_of()`
    现取。这里只做一次性的输入校验：字段完整、主键唯一、`known_at` 不早于
    `trade_date`，以及决策日历落在样本日期范围内。

    决策时点因为历史太短而看不到任何数据、或历史不够 `lookback_sessions`
    做动量计算，是研究早期正常会发生的事（比如样本第一天的决策），不是
    数据契约被破坏——这类"信号算不出来"交给 strategy.py 按"无幸存者"
    处理（等同现金防守），不在这里当成致命错误挡住整个研究（那类边界
    失败专指数据契约本身被破坏，比如决策日历排到了样本范围之外）。
    """
    missing = set(REQUIRED_COLUMNS) - set(raw_data.columns)
    if missing:
        raise ValueError(f"raw_data 缺少必须字段：{sorted(missing)}")
    if raw_data.duplicated(subset=["trade_date", "instrument_id"]).any():
        raise ValueError("raw_data 存在重复的 (trade_date, instrument_id)")
    if (raw_data["known_at"].dt.date < raw_data["trade_date"]).any():
        raise ValueError("存在 known_at 早于 trade_date 的记录（未来函数契约被破坏）")

    prepared = raw_data.sort_values(["trade_date", "instrument_id"]).reset_index(drop=True)
    sample_start, sample_end = prepared["trade_date"].min(), prepared["trade_date"].max()
    for decision_at in decisions:
        if not (sample_start <= decision_at.date() <= sample_end):
            raise ValueError(
                f"决策时点 {decision_at} 落在样本日期范围 [{sample_start}, {sample_end}] 之外"
            )
    return prepared


def visible_as_of(prepared: pd.DataFrame, decision_at: datetime) -> pd.DataFrame:
    """约定 2：只返回 `known_at <= decision_at` 的版本。"""
    return prepared[prepared["known_at"] <= decision_at]


def decision_calendar(
    sessions: list[date], *, every_sessions: int, decision_time: time
) -> list[datetime]:
    """每 `every_sessions` 个交易日一个决策时点，用盘前 `decision_time`
    （见 strategy.py 的理想化 MOC 说明：决策只能看到前一日收盘为止的数据，
    当日收盘价用于成交，跟决策时点是否"当日"无关）。
    """
    return [
        datetime.combine(session, decision_time, tzinfo=CST)
        for idx, session in enumerate(sessions)
        if idx % every_sessions == 0
    ]


def session_offset(sessions: list[date], session: date, offset: int) -> date | None:
    """`session` 之后第 `offset` 个交易日；超出范围返回 `None`。"""
    idx = sessions.index(session)
    target = idx + offset
    return sessions[target] if 0 <= target < len(sessions) else None
