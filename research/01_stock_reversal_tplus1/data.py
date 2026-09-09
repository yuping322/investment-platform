"""data：A 股日线的合成生成、交易日历、涨跌停价、PIT 契约校验。

时间可用性只在这里判断一次（strategy-project-conventions.md 第 5 节）：
下游拿到的每一行都已经是"决策时点真实可见"的，strategy.py 和 backtest.py
不再重复判断同一条记录能不能看。

本仓库不接真实数据源（AGENTS.md：不添加凭证、市场数据），行情由确定性
合成生成器产出。合成的不是"随便一段随机游走"：目标是把
docs/profit_objectives/01_stock_reversal_tplus1 依赖的组合场景一次走全——
月末周末与法定假期、停牌（成交量为 0 与整段缺失两种供应商形态）、一字涨停、
连续跌停、T+1、分红、送转、ST 与退市。价格本身有一个短周期均值回归成分，
否则策略无从检验；参数是刻意设计的场景值，不是任何市场的真实统计量。

涨跌停价、板块比例、结算周期这些**取值**在本仓库产生（config.yaml），
quant-core 只接收它们做判定——依据是 quant-core docs/versioning.md 第 7 节
"会因监管公告改变的取值属于业务仓库"。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

import numpy as np
import pandas as pd
from quant_core.timeseries.universe import dynamic_universe_mask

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
    "up_limit",
    "down_limit",
    "turnover_rate",
    "is_st",
)

# 2024-2025 沪深两市法定休市日（示意用的最小集合：春节、劳动节、国庆、
# 元旦附近）。真实项目换成交易所日历文件；这里只需要它足以让"月末落在周末"
# 和"T+1 跨假期"这两件事真的发生。
_HOLIDAYS = frozenset(
    pd.to_datetime(
        [
            "2024-01-01",
            *pd.date_range("2024-02-09", "2024-02-16").strftime("%Y-%m-%d"),
            "2024-04-04", "2024-04-05",
            "2024-05-01", "2024-05-02", "2024-05-03",
            "2024-06-10",
            "2024-09-16", "2024-09-17",
            *pd.date_range("2024-10-01", "2024-10-07").strftime("%Y-%m-%d"),
            "2025-01-01",
            *pd.date_range("2025-01-28", "2025-02-04").strftime("%Y-%m-%d"),
            "2025-04-04",
            "2025-05-01", "2025-05-02", "2025-05-05",
            "2025-06-02",
            "2025-10-01", "2025-10-02", "2025-10-03", "2025-10-06", "2025-10-07", "2025-10-08",
        ]
    ).date
)


def sessions_between(start: date, end: date) -> list[date]:
    """交易日历：工作日去掉 `_HOLIDAYS`。"""
    out, cur = [], start
    while cur <= end:
        if cur.weekday() < 5 and cur not in _HOLIDAYS:
            out.append(cur)
        cur += timedelta(days=1)
    return out


# ---------------------------------------------------------------------------
# 场景脚本：每一条都对应目标 01 第 5 节点时重点里的一种现实情况。
# 用会话序号而不是"样本长度的分数"定位，延长样本不会往回改变历史
# （06 号项目 tests/test_no_lookahead.py 撞见过这个坑）。
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Scenario:
    """一只标的在合成样本里被安排走过的现实事件。"""

    dividend_at: int | None = None          # 除息日会话序号
    dividend_per_share: float = 0.0
    split_at: int | None = None             # 除权日会话序号（10 转 5 => ratio 1.5）
    split_ratio: float = 1.0
    halt_sessions: tuple[int, ...] = ()     # 停牌：出现在数据里，volume = 0
    missing_sessions: tuple[int, ...] = ()  # 停牌：整段从数据里缺失（另一种供应商形态）
    limit_up_sessions: tuple[int, ...] = () # 一字涨停（开=收=涨停价）
    limit_down_sessions: tuple[int, ...] = ()  # 一字跌停（开=收=跌停价）
    st_from: int | None = None              # 起始 ST（涨跌幅收窄到 5%）
    delist_at: int | None = None            # 退市日：当日及以后不再有行情


# 每个事件的会话序号是**照着策略实际持仓挑的**：一个落在空仓期的除权日
# 什么也检验不了。挑法记在 README"组合场景覆盖"一节，改参数后要重挑。
SCENARIOS: dict[str, Scenario] = {
    # 除息落在持仓中段：现金到账、成本价不变、除息缺口不算亏损。
    "600000.SH": Scenario(dividend_at=80, dividend_per_share=0.30),
    "600519.SH": Scenario(),
    # 一字跌停连续 3 天，正好在持仓期内：想减仓也卖不掉。
    "000001.SZ": Scenario(limit_down_sessions=(112, 113, 114)),
    # 停牌 5 个交易日（跨月末周末），供应商给出 volume=0 的行；
    # 停牌期覆盖一次买入日和一次到期卖出日。
    "002415.SZ": Scenario(halt_sessions=(138, 139, 140, 141, 142)),
    # 同样是停牌，但供应商直接不给这几天的行——core 的 volume<=0 判据看不见，
    # 必须由 prepare_data 先补成停牌 bar。
    "000725.SZ": Scenario(missing_sessions=(150, 151, 152)),
    # 送转：10 转 5，除权日份额 x1.5、成本价 /1.5，落在持仓中段。
    "300750.SZ": Scenario(split_at=92, split_ratio=1.5),
    # 科创板 20% 涨跌幅，且在策略想买的那天一字涨停：买不到。
    "688111.SH": Scenario(limit_up_sessions=(23, 148, 203)),
    # 买入后一直停牌 -> 被 ST -> 退市：仓位卡住卖不掉，最后按回收率了结。
    # 这是 3 日持有期的策略唯一可能被退市套住的现实路径。
    "600007.SH": Scenario(
        halt_sessions=tuple(range(144, 290)), st_from=160, delist_at=290
    ),
}


def _base_price(instrument_id: str) -> float:
    return {
        "600000.SH": 10.0,
        "600519.SH": 168.0,
        "000001.SZ": 11.5,
        "002415.SZ": 32.0,
        "000725.SZ": 4.2,
        "300750.SZ": 185.0,
        "688111.SH": 76.0,
        "600007.SH": 8.0,
    }[instrument_id]


def _limit_pct(board: str, is_st: bool, rules: dict) -> float:
    """涨跌幅比例：ST 优先于板块。这是业务取值，不是 core 的判断。"""
    table = rules["price_limit_pct"]
    return table["st"] if is_st else table[board]


def _round_price(value: float) -> float:
    """A 股报价精确到分。涨跌停价按四舍五入到分取整。"""
    return float(np.round(value + 1e-12, 2))


def generate_synthetic_raw_bars(config: dict) -> pd.DataFrame:
    """按 config 生成一段包含全部场景的合成 A 股日线长表。

    返回的是**原始供应商形态**：缺失的停牌日就是缺失的，退市后没有行；
    规范化和可见性判断在 `prepare_data`。
    """
    sample = config["sample"]
    rules = config["market_rules"]
    sessions = sessions_between(
        date.fromisoformat(sample["start_date"]), date.fromisoformat(sample["end_date"])
    )
    rows: list[dict] = []

    for member_index, member in enumerate(config["universe"]):
        instrument_id = member["instrument_id"]
        board = member["board"]
        # 每只标的一条**独立**的随机流，种子由 (seed, 在 universe 中的位置)
        # 决定。共用一个 Generator 会让每只标的抽走的次数取决于样本长度，
        # 于是"把样本尾部延长一年"会往回改变后面标的的早期价格——一种由
        # 数据生成器自己制造的未来数据。tests/test_conventions.py 的
        # test_extending_the_sample_does_not_change_earlier_targets 撞见过。
        rng = np.random.default_rng([sample["synthetic_seed"], member_index])
        scenario = SCENARIOS[instrument_id]
        price = _base_price(instrument_id)
        prev_close = price
        # 短周期均值回归：价格围绕自身 20 日均线回摆，幅度对每只标的固定，
        # 这样 H1（负偏离后修复）在合成数据里确实存在，可以被证伪也可以被证实。
        recent: list[float] = []

        for idx, session in enumerate(sessions):
            if scenario.delist_at is not None and idx >= scenario.delist_at:
                break
            if idx in scenario.missing_sessions:
                recent.append(prev_close)
                continue

            is_st = scenario.st_from is not None and idx >= scenario.st_from
            pct = _limit_pct(board, is_st, rules)
            up_limit = _round_price(prev_close * (1 + pct))
            down_limit = _round_price(prev_close * (1 - pct))

            if idx in scenario.halt_sessions:
                rows.append(
                    _bar(session, instrument_id, prev_close, prev_close, prev_close, prev_close,
                         volume=0.0, turnover_rate=0.0, up_limit=up_limit,
                         down_limit=down_limit, is_st=is_st)
                )
                recent.append(prev_close)
                continue

            if idx in scenario.limit_up_sessions:
                close = up_limit
                open_ = up_limit
                high = low = up_limit
                volume = rng.uniform(2e5, 5e5)  # 一字板成交极少
            elif idx in scenario.limit_down_sessions:
                close = open_ = high = low = down_limit
                volume = rng.uniform(1e5, 3e5)
            else:
                mean_level = float(np.mean(recent[-config["strategy"]["ma_window"]:])) if recent else prev_close
                reversion = 0.06 * (mean_level - prev_close) / prev_close
                drift = rng.normal(0.0002, 0.018)
                close = prev_close * (1 + reversion + drift)
                close = float(np.clip(close, down_limit, up_limit))
                open_ = float(np.clip(prev_close * (1 + rng.normal(0.0, 0.008)), down_limit, up_limit))
                high = max(open_, close) * (1 + abs(rng.normal(0.0, 0.004)))
                low = min(open_, close) * (1 - abs(rng.normal(0.0, 0.004)))
                high = float(np.clip(high, down_limit, up_limit))
                low = float(np.clip(low, down_limit, up_limit))
                volume = rng.uniform(5e6, 4e7)

            if scenario.split_at is not None and idx == scenario.split_at:
                # 除权：价格按比例下移，涨跌停价已按未除权的 prev_close 算过，
                # 这里连同它们一起除权——A 股的涨跌停基准是**除权后**的前收盘。
                factor = scenario.split_ratio
                open_, high, low, close = (v / factor for v in (open_, high, low, close))
                up_limit = _round_price(prev_close / factor * (1 + pct))
                down_limit = _round_price(prev_close / factor * (1 - pct))
            if scenario.dividend_at is not None and idx == scenario.dividend_at:
                amount = scenario.dividend_per_share
                open_, high, low, close = (v - amount for v in (open_, high, low, close))
                up_limit = _round_price((prev_close - amount) * (1 + pct))
                down_limit = _round_price((prev_close - amount) * (1 - pct))

            rows.append(
                _bar(session, instrument_id, open_, high, low, close, volume=volume,
                     turnover_rate=float(volume / _float_shares(instrument_id)),
                     up_limit=up_limit, down_limit=down_limit, is_st=is_st)
            )
            prev_close = close
            recent.append(close)

    return pd.DataFrame(rows, columns=list(REQUIRED_COLUMNS))


def _float_shares(instrument_id: str) -> float:
    """流通股本（股），只用来把成交量换成换手率。"""
    return {
        "600000.SH": 2.9e10,
        "600519.SH": 1.2e9,
        "000001.SZ": 1.9e10,
        "002415.SZ": 9.0e9,
        "000725.SZ": 2.2e10,
        "300750.SZ": 4.0e9,
        "688111.SH": 1.4e9,
        "600007.SH": 1.5e9,
    }[instrument_id]


def _bar(session, instrument_id, open_, high, low, close, *, volume, turnover_rate,
         up_limit, down_limit, is_st) -> dict:
    return {
        "trade_date": session,
        "instrument_id": instrument_id,
        # 日线在收盘后可用。信息可用时间与交易日是两件事，这里显式写出来，
        # 下游据此判断"决策时点能看到哪一行"。
        "known_at": datetime.combine(session, time(15, 30), tzinfo=CST),
        "open": _round_price(open_),
        "high": _round_price(high),
        "low": _round_price(low),
        "close": _round_price(close),
        "volume": float(volume),
        "amount": float(volume) * _round_price(close),
        "up_limit": up_limit,
        "down_limit": down_limit,
        "turnover_rate": float(turnover_rate),
        "is_st": bool(is_st),
    }


@dataclass(frozen=True)
class PreparedData:
    """规范化后的可用数据。

    `bars` 是长表，`(trade_date, instrument_id)` 唯一；`listed` 是
    (trade_date x instrument_id) 的在市矩阵，由
    `quant_core.timeseries.universe.dynamic_universe_mask` 从上市区间算出
    ——用它而不是"这天有没有行情"，是因为停牌日仍然在市（还持有仓位、
    仍会收到分红），只是不能成交。停牌与在市是两件事，分开判断一次。
    """

    bars: pd.DataFrame
    sessions: list[date]
    listed: pd.DataFrame
    delisting_dates: dict[str, date]


def prepare_data(raw: pd.DataFrame, config: dict) -> PreparedData:
    """字段校验、主键校验、在市区间、停牌行补齐。

    停牌的两种供应商形态在这里合并成一种下游语义：整段缺失的日子补回
    成 `volume=0` 的行。这样 backtest 只需要认识一种"不可成交"，
    而不必同时记住"没有这一行"和"这一行 volume 是 0"。
    """
    missing = set(REQUIRED_COLUMNS) - set(raw.columns)
    if missing:
        raise ValueError(f"raw bars 缺少字段：{sorted(missing)}")
    if raw.duplicated(["trade_date", "instrument_id"]).any():
        raise ValueError("raw bars 的 (trade_date, instrument_id) 不唯一")

    sample = config["sample"]
    sessions = sessions_between(
        date.fromisoformat(sample["start_date"]), date.fromisoformat(sample["end_date"])
    )
    session_index = pd.DatetimeIndex(pd.to_datetime(sessions))

    delisting_dates: dict[str, date] = {}
    memberships: list[tuple[str, object, object | None]] = []
    for member in config["universe"]:
        instrument_id = member["instrument_id"]
        scenario = SCENARIOS[instrument_id]
        end = None
        if scenario.delist_at is not None:
            delisting_dates[instrument_id] = sessions[scenario.delist_at]
            end = sessions[scenario.delist_at - 1]
        memberships.append((instrument_id, sessions[0], end))

    listed = dynamic_universe_mask(memberships, session_index)

    filled: list[pd.DataFrame] = []
    for instrument_id, group in raw.groupby("instrument_id", sort=True):
        listed_sessions = [s for s in sessions if listed.loc[pd.Timestamp(s), instrument_id]]
        indexed = group.set_index("trade_date").reindex(listed_sessions)
        gap = indexed["close"].isna()
        if gap.any():
            # 补一根"停牌 bar"：价格沿用最后一次收盘，成交为 0。
            indexed[["open", "high", "low", "close"]] = indexed[
                ["open", "high", "low", "close"]
            ].ffill()
            indexed["up_limit"] = indexed["up_limit"].ffill()
            indexed["down_limit"] = indexed["down_limit"].ffill()
            indexed.loc[gap, ["volume", "amount", "turnover_rate"]] = 0.0
            indexed["is_st"] = indexed["is_st"].ffill().fillna(False).astype(bool)
            indexed.loc[gap, "known_at"] = [
                datetime.combine(s, time(15, 30), tzinfo=CST) for s in indexed.index[gap]
            ]
        indexed["instrument_id"] = instrument_id
        filled.append(indexed.reset_index(names="trade_date"))

    bars = pd.concat(filled, ignore_index=True)[list(REQUIRED_COLUMNS)]
    bars = bars.sort_values(["trade_date", "instrument_id"], ignore_index=True)
    if bars[["open", "high", "low", "close"]].isna().any().any():
        raise ValueError("补齐后仍有缺价的 bar：合成生成器和在市区间不一致")
    return PreparedData(
        bars=bars, sessions=sessions, listed=listed, delisting_dates=delisting_dates
    )


def visible_as_of(prepared: PreparedData, decision_at: datetime) -> pd.DataFrame:
    """决策时点 `decision_at` 合法可见的全部行。

    这是本项目唯一判断"这行数据能不能看"的地方。判据是 `known_at`，
    不是 `trade_date`——收盘后才有的日线不能被同一天盘中的决策使用。
    """
    return prepared.bars.loc[prepared.bars["known_at"] <= decision_at]


def panel(bars: pd.DataFrame, column: str) -> pd.DataFrame:
    """长表取一列转成 (trade_date x instrument_id) 面板，供 core 的面板函数使用。"""
    wide = bars.pivot(index="trade_date", columns="instrument_id", values=column)
    wide.index = pd.DatetimeIndex(pd.to_datetime(wide.index))
    return wide.sort_index()
