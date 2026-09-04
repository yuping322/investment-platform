"""数据层：取数、PIT 存储、可见性截断。

真实仓库在这里接数据源（tushare / akshare / 理杏仁 ...）。骨架用确定性
合成数据，理由是：样例一旦依赖真实数据源就会腐烂（token 过期、字段改名、
接口下线），而样例的价值在于形状，不在于内容。

跨仓库约定 1：时间戳只用 event_at / published_at / known_at /
ingested_at / decision_at 五个名字。
跨仓库约定 2：只读 known_at <= decision_at 的版本。
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

CST = timezone(timedelta(hours=8))


@dataclass(frozen=True)
class Bar:
    """一根日线。up_limit / down_limit 由数据源提供，不由收盘价反推。"""

    symbol: str
    trade_date: date
    close: float
    volume: float
    up_limit: float
    down_limit: float
    known_at: datetime  # 该版本最早可被策略合法使用的时间

    @property
    def suspended(self) -> bool:
        return self.volume <= 0


def sessions_between(start: date, end: date) -> list[date]:
    """交易日历。骨架用"跳过周末"近似；真实仓库换成交易所日历。"""
    out, cur = [], start
    while cur <= end:
        if cur.weekday() < 5:
            out.append(cur)
        cur += timedelta(days=1)
    return out


def generate_bars(symbols: list[str], sessions: list[date], *, seed: int = 20260904) -> list[Bar]:
    """确定性合成行情。同一 seed 永远得到同一结果。

    刻意制造两种边界情况，让骨架的测试有东西可测：
      - 每 17 个 session 让第一只标的停牌（volume=0）
      - 每 23 个 session 让第二只标的涨停（close == up_limit）
    """
    rng = random.Random(seed)
    prices = {s: 10.0 + i for i, s in enumerate(symbols)}
    bars: list[Bar] = []
    for idx, session in enumerate(sessions):
        for pos, symbol in enumerate(symbols):
            prev = prices[symbol]
            close = round(max(1.0, prev * (1.0 + rng.gauss(0.0005, 0.02))), 2)
            up_limit = round(prev * 1.1, 2)
            down_limit = round(prev * 0.9, 2)
            volume = round(rng.uniform(1e6, 5e6), 0)
            if pos == 0 and idx % 17 == 16:
                volume = 0.0
            if pos == 1 and idx % 23 == 22:
                close = up_limit
            prices[symbol] = close
            bars.append(
                Bar(
                    symbol=symbol,
                    trade_date=session,
                    close=close,
                    volume=volume,
                    up_limit=up_limit,
                    down_limit=down_limit,
                    # 收盘后次日开盘前可用；真实仓库按数据源实际到达时间填
                    known_at=datetime.combine(session, time(18, 0), tzinfo=CST),
                )
            )
    return bars


def visible_bars(bars: list[Bar], decision_at: datetime) -> list[Bar]:
    """约定 2：只返回决策时点真的能看到的版本。

    所有下游计算都必须从这个函数取数据。绕过它就等于打开了未来函数。
    """
    return [b for b in bars if b.known_at <= decision_at]


def close_panel(bars: list[Bar]) -> dict[str, list[tuple[date, float]]]:
    """按标的整理成有序收盘价序列。"""
    panel: dict[str, list[tuple[date, float]]] = {}
    for bar in bars:
        panel.setdefault(bar.symbol, []).append((bar.trade_date, bar.close))
    for series in panel.values():
        series.sort()
    return panel


def amount_panel(bars: list[Bar]) -> dict[str, list[tuple[date, float]]]:
    """按标的整理成有序成交额（close * volume）序列。

    给 account/liquidity.py 算 ADV（近 N 日平均成交额）用——流动性判断
    看的是成交额而不是成交量，不同价位的股票才有可比性。
    """
    panel: dict[str, list[tuple[date, float]]] = {}
    for bar in bars:
        panel.setdefault(bar.symbol, []).append((bar.trade_date, bar.close * bar.volume))
    for series in panel.values():
        series.sort()
    return panel


def latest_bars(bars: list[Bar]) -> dict[str, Bar]:
    """每个标的最后一根可见 bar。"""
    out: dict[str, Bar] = {}
    for bar in sorted(bars, key=lambda b: b.trade_date):
        out[bar.symbol] = bar
    return out
