"""账本：现金、持仓、成交的权威记录。

跨仓库约定 3：钱一律 Decimal，进账本前按币种精度量化。
跨仓库约定 4：每个仓库有自己的账本，不与其他账户共用。汇总只在读取时发生。

账本是不可变的：apply_fill 返回新账本，旧的不动。这样任一天的状态都能
从初始状态重放出来，不依赖"当前对象被改成了什么样"。
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal


def quantize(amount: Decimal, precision: Decimal) -> Decimal:
    """约定 3：进账本前量化。ROUND_HALF_UP 是显式选择，不是语言默认。"""
    return amount.quantize(precision, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Lot:
    """一笔建仓批次。记 trade_date 是为了算 T+N 可卖量。"""

    trade_date: date
    quantity: int
    price: Decimal


@dataclass(frozen=True)
class Fill:
    symbol: str
    side: str  # "buy" | "sell"
    quantity: int
    price: Decimal
    fee: Decimal
    trade_date: date


@dataclass(frozen=True)
class Ledger:
    cash: Decimal
    lots: dict[str, tuple[Lot, ...]]
    fills: tuple[Fill, ...]
    realized_pnl: Decimal
    total_fees: Decimal
    initial_cash: Decimal

    @staticmethod
    def opening(initial_cash: Decimal) -> Ledger:
        return Ledger(
            cash=initial_cash,
            lots={},
            fills=(),
            realized_pnl=Decimal("0"),
            total_fees=Decimal("0"),
            initial_cash=initial_cash,
        )

    def quantity(self, symbol: str) -> int:
        return sum(lot.quantity for lot in self.lots.get(symbol, ()))

    def sellable_quantity(
        self, symbol: str, *, as_of: date, sessions: list[date], settlement_sessions: int
    ) -> int:
        """T+N：只有结算日已到的批次可卖。"""
        index = {session: i for i, session in enumerate(sessions)}
        if as_of not in index:
            return 0
        cutoff = index[as_of] - settlement_sessions
        return sum(
            lot.quantity
            for lot in self.lots.get(symbol, ())
            if index.get(lot.trade_date, 10**9) <= cutoff
        )

    def market_value(self, prices: dict[str, Decimal]) -> Decimal:
        total = Decimal("0")
        for symbol, lots in self.lots.items():
            if symbol in prices:
                total += prices[symbol] * sum(lot.quantity for lot in lots)
        return total

    def equity(self, prices: dict[str, Decimal]) -> Decimal:
        return self.cash + self.market_value(prices)


def apply_fill(ledger: Ledger, fill: Fill, *, cash_precision: Decimal) -> Ledger:
    """把一笔成交入账，返回新账本。旧账本不变。"""
    lots = dict(ledger.lots)
    gross = quantize(fill.price * fill.quantity, cash_precision)
    fee = quantize(fill.fee, cash_precision)
    realized = ledger.realized_pnl

    if fill.side == "buy":
        cash = ledger.cash - gross - fee
        lots[fill.symbol] = lots.get(fill.symbol, ()) + (
            Lot(trade_date=fill.trade_date, quantity=fill.quantity, price=fill.price),
        )
    elif fill.side == "sell":
        cash = ledger.cash + gross - fee
        remaining = fill.quantity
        kept: list[Lot] = []
        cost = Decimal("0")
        for lot in lots.get(fill.symbol, ()):  # 先进先出
            if remaining <= 0:
                kept.append(lot)
                continue
            take = min(remaining, lot.quantity)
            cost += lot.price * take
            remaining -= take
            if lot.quantity > take:
                kept.append(replace(lot, quantity=lot.quantity - take))
        if remaining > 0:
            raise ValueError(f"卖出数量超过持仓：{fill.symbol} 缺 {remaining} 股")
        realized = realized + quantize(gross - cost - fee, cash_precision)
        if kept:
            lots[fill.symbol] = tuple(kept)
        else:
            lots.pop(fill.symbol, None)
    else:
        raise ValueError(f"未知方向：{fill.side}")

    return Ledger(
        cash=quantize(cash, cash_precision),
        lots=lots,
        fills=ledger.fills + (fill,),
        realized_pnl=realized,
        total_fees=ledger.total_fees + fee,
        initial_cash=ledger.initial_cash,
    )


def check_conservation(ledger: Ledger, *, cash_precision: Decimal) -> None:
    """现金勾稽：期初现金 + 卖出所得 - 买入支出 - 全部费用 == 当前现金。

    这个恒等式跟策略无关，任何账本都必须满足。它是最便宜的正确性保险。
    """
    expected = ledger.initial_cash
    for fill in ledger.fills:
        gross = quantize(fill.price * fill.quantity, cash_precision)
        expected += gross if fill.side == "sell" else -gross
        expected -= quantize(fill.fee, cash_precision)
    expected = quantize(expected, cash_precision)
    if expected != ledger.cash:
        raise AssertionError(f"现金勾稽失败：账本 {ledger.cash} != 重算 {expected}")
