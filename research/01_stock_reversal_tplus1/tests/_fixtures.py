"""测试共用的小夹具：一天的 bar、一本账、一段日历。

这里刻意不复用 data.py 的合成生成器：场景测试要证伪的是"给定这一根 bar，
规则有没有生效"，用手工构造的两三行数据比在 485 天的回测里找一天更容易
读，也不会因为改了策略参数就失效。
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quant_core.accounting.types import AccountState, Position

from backtest import Book, DayEvent

SESSIONS = [
    date(2024, 3, 25),
    date(2024, 3, 26),
    date(2024, 3, 27),
    date(2024, 3, 28),
    date(2024, 3, 29),
    date(2024, 4, 1),   # 3/30、3/31 是周末：月末落在周末，T+1 要跨过去
    date(2024, 4, 2),
    date(2024, 4, 3),
]
CALENDAR = np.array([np.datetime64(s) for s in SESSIONS])


def config(**overrides) -> dict:
    """一份最小但完整的配置，字段与 config.yaml 同名。"""
    base = {
        "sample": {"initial_aum": 1_000_000.0},
        "market_rules": {
            "settlement_days": 1,
            "lot_size": 100,
            "min_order_value": 5000.0,
            "limit_seal_tolerance": 0.001,
        },
        "costs": {
            "commission_bps": 2.5,
            "commission_min": 5.0,
            "stamp_duty_bps": 5.0,
            "transfer_fee_bps": 0.1,
            "slippage_bps": 0.0,
        },
        "corporate_actions": {"dividend_tax_rate": 0.20, "delisting_recovery_rate": 0.35},
    }
    for section, values in overrides.items():
        base[section] = {**base[section], **values}
    return base


def bars(rows: dict[str, dict]) -> pd.DataFrame:
    """`{instrument_id: {open, close, up_limit, down_limit, volume}}` -> bar 表。"""
    frame = pd.DataFrame.from_dict(rows, orient="index")
    frame.index.name = "instrument_id"
    return frame


def book(cash: float, positions: dict[str, Position] | None = None,
         lots: dict[str, list] | None = None) -> Book:
    return Book(
        account=AccountState(cash=cash, positions=MappingProxyType(positions or {})),
        lots=MappingProxyType(lots or {}),
    )


def event(session: date, bar_rows: dict, targets: dict, *, actions=(), delistings=()) -> DayEvent:
    return DayEvent(
        session=session,
        bars=bars(bar_rows),
        targets=pd.Series(targets, dtype=float),
        actions=list(actions),
        delistings=list(delistings),
    )
