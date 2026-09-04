"""执行层：从目标权重到实际成交。

这一层回答"能不能买到、买多少、花多少钱"。制度判定（涨跌停/停牌/T+N）
和成本计算都在这里，但**规则数值全部来自 config**，不硬编码。

分工：
    target      想持有什么（不管能不能买到）
    execute     能不能成交、成交多少、花多少（本文件）
    ledger      成交之后账户变成什么样
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from account.config import Costs, Rules
from account.data import Bar
from account.ledger import Fill, Ledger


def is_buyable(bar: Bar) -> bool:
    """停牌或封涨停买不进。真实仓库可能还要加 ST、退市、新股等判据。"""
    return not bar.suspended and bar.close < bar.up_limit


def is_sellable(bar: Bar) -> bool:
    """停牌或封跌停卖不出。"""
    return not bar.suspended and bar.close > bar.down_limit


def round_to_lot(quantity: int, *, lot_size: int) -> int:
    """向零取整到整手。向零是刻意选择：宁可少买，不可反向。"""
    return (abs(quantity) // lot_size) * lot_size * (1 if quantity >= 0 else -1)


def fee_for(gross: Decimal, side: str, costs: Costs) -> Decimal:
    """成本 = 佣金 + 滑点(+ 卖出印花税)。费率来自 config，不写死在这里。"""
    rate = costs.commission + costs.slippage
    if side == "sell":
        rate += costs.stamp_tax_on_sell
    return gross * rate


def plan_fills(
    ledger: Ledger,
    targets: dict[str, float],
    bars: dict[str, Bar],
    *,
    trade_date: date,
    sessions: list[date],
    costs: Costs,
    rules: Rules,
) -> list[Fill]:
    """先卖后买，卖出释放的现金可用于买入。跳过不可成交的标的。"""
    equity = ledger.equity({s: Decimal(str(b.close)) for s, b in bars.items()})
    fills: list[Fill] = []
    cash = ledger.cash

    # 1) 卖出：目标里没有的、或超出目标数量的部分
    for symbol in sorted(ledger.lots):
        bar = bars.get(symbol)
        if bar is None or not is_sellable(bar):
            continue
        price = Decimal(str(bar.close))
        target_qty = round_to_lot(
            int(equity * Decimal(str(targets.get(symbol, 0.0))) / price), lot_size=rules.lot_size
        )
        excess = ledger.quantity(symbol) - target_qty
        if excess <= 0:
            continue
        sellable = ledger.sellable_quantity(
            symbol,
            as_of=trade_date,
            sessions=sessions,
            settlement_sessions=rules.settlement_sessions,
        )
        qty = round_to_lot(min(excess, sellable), lot_size=rules.lot_size)
        if qty <= 0:
            continue
        gross = price * qty
        fee = fee_for(gross, "sell", costs)
        cash += gross - fee
        fills.append(Fill(symbol, "sell", qty, price, fee, trade_date))

    # 2) 买入：补足到目标数量，受可用现金约束
    for symbol in sorted(targets):
        bar = bars.get(symbol)
        if bar is None or not is_buyable(bar):
            continue
        price = Decimal(str(bar.close))
        target_qty = round_to_lot(
            int(equity * Decimal(str(targets[symbol])) / price), lot_size=rules.lot_size
        )
        shortfall = target_qty - ledger.quantity(symbol)
        if shortfall <= 0:
            continue
        rate = Decimal("1") + costs.commission + costs.slippage
        affordable = round_to_lot(int(cash / (price * rate)), lot_size=rules.lot_size)
        qty = min(shortfall, affordable)
        if qty <= 0:
            continue
        gross = price * qty
        fee = fee_for(gross, "buy", costs)
        cash -= gross + fee
        fills.append(Fill(symbol, "buy", qty, price, fee, trade_date))

    return fills
