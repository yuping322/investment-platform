"""执行层：从目标权重到实际成交。

这一层回答"能不能买到、买多少、花多少钱"。制度判定（涨跌停/停牌/T+N）
和成本计算都在这里，但**规则数值全部来自 config**，不硬编码。

分工：
    target      想持有什么（不管能不能买到）
    execute     能不能成交、成交多少、花多少（本文件）
    ledger      成交之后账户变成什么样

滑点/冲击成本调用 quant_core.execution.cost（ADV 分档查表用
`tiered_slippage`，冲击成本用 `almgren_chriss_impact`）——两个都是确定型
公式，账户只提供"用哪张表""这只标的 ADV/波动率是多少"，不重新实现公式
本身。见 account/liquidity.py、account/config.py::Costs 的说明。

新股冷启动判据用 quant_core.timeseries.pit.trading_days_since_first_seen
算"这只标的距首次出现过了几个交易日"——这一步是纯计数，不是业务判断；
"冷启动阈值定多少天"（config.py::Rules.new_listing_cooldown_sessions）
才是业务判断。
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import numpy as np
from quant_core.execution.cost import almgren_chriss_impact, tiered_slippage

from account.config import Costs, Rules
from account.data import Bar
from account.ledger import Fill, Ledger


def is_buyable(bar: Bar, *, tenure_sessions: int | None, cooldown_sessions: int) -> bool:
    """停牌、封涨停、或还没过新股冷启动期，买不进。

    真实仓库可能还要加 ST、退市等判据。`tenure_sessions` 缺失（该标的
    还没有可见历史，理论上不会发生——出现在这里说明该标的至少有当日一根
    bar）时不做冷启动过滤，交给停牌/涨停判据兜底。
    """
    if bar.suspended or bar.close >= bar.up_limit:
        return False
    return tenure_sessions is None or tenure_sessions >= cooldown_sessions


def is_sellable(bar: Bar) -> bool:
    """停牌或封跌停卖不出。"""
    return not bar.suspended and bar.close > bar.down_limit


def round_to_lot(quantity: int, *, lot_size: int) -> int:
    """向零取整到整手。向零是刻意选择：宁可少买，不可反向。"""
    return (abs(quantity) // lot_size) * lot_size * (1 if quantity >= 0 else -1)


def fee_for(
    gross: Decimal,
    side: str,
    costs: Costs,
    *,
    adv_percentile: float | None,
    adv_absolute: float | None,
    daily_volatility: float | None,
) -> Decimal:
    """成本 = 佣金 + ADV 分档滑点 + Almgren-Chriss 冲击成本 (+ 卖出印花税)。

    分档表、冲击系数来自 config；分档查表和冲击公式本身来自
    quant_core.execution.cost，账户不重新实现这两个公式（见模块说明）。

    adv_percentile 缺失（该标的历史不足一个 ADV 窗口）时按 0.0 传给
    `tiered_slippage`——0.0 落不进任何分档阈值，天然退到
    `adv_tier_default_bps`（最保守、滑点最高那一档），这是刻意选择：
    流动性未知时按最贵算，不是按 0 处理（0 会低估成本，方向反了）。
    adv_absolute/daily_volatility 缺失时冲击成本项为 0——没有 ADV 绝对值
    就没法算参与率，宁可少算一项成本，也不要拿缺失数据硬凑一个数字。
    """
    rate = costs.commission
    if side == "sell":
        rate += costs.stamp_tax_on_sell

    percentile = adv_percentile if adv_percentile is not None else 0.0
    slippage_bps = float(
        tiered_slippage(
            np.array([percentile]), tiers=costs.adv_tiers, default_bps=costs.adv_tier_default_bps
        )[0]
    )
    rate += Decimal(str(slippage_bps)) / Decimal(10000)

    if adv_absolute is not None and adv_absolute > 0 and daily_volatility is not None:
        impact_bps = almgren_chriss_impact(
            trade_value=float(gross), adv_20d=adv_absolute, daily_volatility=daily_volatility
        )
        rate += Decimal(str(impact_bps)) / Decimal(10000)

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
    adv_absolute: dict[str, float],
    adv_percentile: dict[str, float],
    daily_volatility: dict[str, float],
    tenure_sessions: dict[str, int],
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
        fee = fee_for(
            gross,
            "sell",
            costs,
            adv_percentile=adv_percentile.get(symbol),
            adv_absolute=adv_absolute.get(symbol),
            daily_volatility=daily_volatility.get(symbol),
        )
        cash += gross - fee
        fills.append(Fill(symbol, "sell", qty, price, fee, trade_date))

    # 2) 买入：补足到目标数量，受可用现金约束
    for symbol in sorted(targets):
        bar = bars.get(symbol)
        if bar is None or not is_buyable(
            bar,
            tenure_sessions=tenure_sessions.get(symbol),
            cooldown_sessions=rules.new_listing_cooldown_sessions,
        ):
            continue
        price = Decimal(str(bar.close))
        target_qty = round_to_lot(
            int(equity * Decimal(str(targets[symbol])) / price), lot_size=rules.lot_size
        )
        shortfall = target_qty - ledger.quantity(symbol)
        if shortfall <= 0:
            continue

        # 可承受费率按 shortfall（本次最多可能买的数量）这个上界估算冲击
        # 成本——冲击成本随成交金额单调不减，用上界估算得到的费率不会低
        # 于用实际成交量算出的费率，所以按它倒推的 affordable 只会偏保
        # 守，不会让现金算穿。
        percentile = adv_percentile.get(symbol, 0.0)
        slippage_bps = float(
            tiered_slippage(
                np.array([percentile]), tiers=costs.adv_tiers, default_bps=costs.adv_tier_default_bps
            )[0]
        )
        rate = Decimal(1) + costs.commission + Decimal(str(slippage_bps)) / Decimal(10000)
        adv_abs = adv_absolute.get(symbol)
        vol = daily_volatility.get(symbol)
        if adv_abs is not None and adv_abs > 0 and vol is not None:
            worst_case_notional = float(price * shortfall)
            impact_bps = almgren_chriss_impact(
                trade_value=worst_case_notional, adv_20d=adv_abs, daily_volatility=vol
            )
            rate += Decimal(str(impact_bps)) / Decimal(10000)

        affordable = round_to_lot(int(cash / (price * rate)), lot_size=rules.lot_size)
        qty = min(shortfall, affordable)
        if qty <= 0:
            continue
        gross = price * qty
        fee = fee_for(
            gross,
            "buy",
            costs,
            adv_percentile=adv_percentile.get(symbol),
            adv_absolute=adv_absolute.get(symbol),
            daily_volatility=daily_volatility.get(symbol),
        )
        cash -= gross + fee
        fills.append(Fill(symbol, "buy", qty, price, fee, trade_date))

    return fills
