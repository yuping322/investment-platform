"""配置：所有会变的数值集中在这里（跨仓库约定 5）。

成本假设和制度参数不许散落在计算过程中。复制本骨架后，改这里即可，
不用去各个计算文件里翻。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class Costs:
    """成本假设。单边费率，卖出额外收印花税。"""

    commission: Decimal = Decimal("0.0003")
    slippage: Decimal = Decimal("0.0005")
    stamp_tax_on_sell: Decimal = Decimal("0.0005")


@dataclass(frozen=True)
class Rules:
    """交易所制度参数。会随监管变化，所以是参数不是常量。"""

    lot_size: int = 100
    settlement_sessions: int = 1  # T+1
    cash_precision: Decimal = Decimal("0.01")


@dataclass(frozen=True)
class AccountConfig:
    account_id: str = "skeleton-demo"
    schema_version: str = "1.0.0"
    initial_cash: Decimal = Decimal("1000000.00")
    top_n: int = 3
    lookback_sessions: int = 20
    costs: Costs = field(default_factory=Costs)
    rules: Rules = field(default_factory=Rules)


DEFAULT = AccountConfig()
