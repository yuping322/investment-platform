"""backtest：目标权重 -> 成交、成本、收益、净值。

本项目跑**两条**执行路径，因为这份研究要回答的正是目标 01 第 11 节的停止
条件之一——"排除不可成交样本后优势是否消失"：

1. `run_vectorized`：理想化参照。权重矩阵 × 开盘到开盘收益，成本按换手率
   的 bps 模型扣。没有股数、没有现金、没有 T+1、没有涨跌停、没有停牌。
   委托给 `quant_core.backtest.backtest_weights`，本项目不重写这套数学。
2. `run_ledger`：逐日事件回放。真的按手数下单、真的受 T+1 约束、封板和
   停牌真的成交不了、分红送转真的进账本、退市真的按回收率了结。状态转移
   全部委托给 `quant_core.accounting`，可成交性判定全部委托给
   `quant_core.market_rules`，事件折叠委托给 `quant_core.backtest.fold_events`。

两条路径的差额不是误差，是**证据**：它就是"现实执行摩擦吃掉了多少"。
`quant_core.backtest.reconcile_vectorized_and_event_results` 负责给出这个
差额的上界，`compare_paths` 负责把两条净值对齐成一张可读的表。

交易规则的取值（涨跌幅比例、印花税、佣金下限、手数、T+N）全部来自
config.yaml，core 只接收它们做判断——见 quant-core ADR-0005。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from types import MappingProxyType

import numpy as np
import pandas as pd
from quant_core.accounting.ledger import apply_dividend, apply_fill, apply_split
from quant_core.accounting.types import AccountState, Dividend, Fill, Position, Split
from quant_core.accounting.valuation import portfolio_equity
from quant_core.backtest.comparison import compare_paths, reconcile_vectorized_and_event_results
from quant_core.backtest.folding import fold_events
from quant_core.backtest.vectorized import backtest_weights
from quant_core.market_rules.settlement import sellable_quantity
from quant_core.market_rules.sizing import meets_minimum, round_to_lot
from quant_core.market_rules.tradability import is_buyable, is_sellable
from quant_core.timeseries.universe import delisting_return

from data import SCENARIOS, PreparedData, panel

# `sellable_quantity` 会为**每一笔** lot 算 T+N 结算日，包括今天刚买的那笔；
# 当 as_of 落在日历末尾时，core 走不出 settlement_days 步就抛
# ValueError，而不是回答"这笔还没结算"。所以传给 core 的日历要比样本长。
# 这是一条真实的消费方发现，记在 README 的"语义核对"一节。
_CALENDAR_PADDING_SESSIONS = 10


@dataclass(frozen=True)
class Book:
    """事件折叠的状态：账户 + 每只标的的建仓批次。

    `lots` 是 `(建仓交易日, 剩余股数)` 的列表，先进先出消耗——
    `quant_core.market_rules.settlement.sellable_quantity` 明确把批次配对规则
    留给调用方，这里选 FIFO 并只在这一处实现。
    """

    account: AccountState
    lots: MappingProxyType


@dataclass(frozen=True)
class LedgerResult:
    daily: pd.DataFrame
    audit: pd.DataFrame


def _fee(notional: float, *, side: str, costs: dict) -> dict[str, float]:
    """A 股实际费用**分项**：佣金（有下限）+ 过户费（双边）+ 印花税（仅卖出）。

    返回分项而不是一个合计数，是因为 conventions 4.3 要求审计表保留
    "佣金、税费、价差/滑点和冲击成本分项"——一个合计数没法回答"这轮到底
    是被印花税吃掉的还是被佣金下限吃掉的"。

    这是业务口径，不是 core 的公式：哪些费用计入、单边还是双边、印花税
    归属哪一侧，按 quant-core ADR-0006 属于第二档，由调用方决定。
    """
    return {
        "commission": max(notional * costs["commission_bps"] / 1e4, costs["commission_min"]),
        "transfer_fee": notional * costs["transfer_fee_bps"] / 1e4,
        "stamp_duty": notional * costs["stamp_duty_bps"] / 1e4 if side == "sell" else 0.0,
    }


def cost_rate_model(costs: dict):
    """把 config 的费率折成 `backtest_weights` 要的"换手率 -> 成本率"函数。

    `backtest_weights` 传进来的是**单边**换手率 `sum(|Δw|)/2`，所以实际
    换手的名义金额是它的两倍（买一半、卖一半）；印花税只落在卖出那一半。
    佣金下限在这里表达不了——理想路径没有股数和笔数，这正是它理想的地方。
    """
    per_side = (costs["commission_bps"] + costs["transfer_fee_bps"] + costs["slippage_bps"]) / 1e4
    stamp = costs["stamp_duty_bps"] / 1e4

    def model(turnover: pd.Series) -> pd.Series:
        return turnover * 2.0 * per_side + turnover * stamp

    return model


def run_vectorized(prepared: PreparedData, weights: pd.DataFrame, config: dict):
    """理想化路径：`quant_core.backtest.backtest_weights`。

    收益用**开盘到开盘**：目标在 T 日开盘成交，赚到的就是 open_T 到
    open_{T+1} 这一段，因此 `lag=1` 恰好对上（权重按成交日索引，core 把它
    shift 一格去乘下一格的开盘收益）。用收盘价收益会把 T-1 收盘到 T 开盘
    这段没持有的跳空也算进来。
    """
    open_prices = panel(prepared.bars, "open").reindex(columns=weights.columns)
    returns = open_prices.pct_change().fillna(0.0)
    return backtest_weights(
        weights, returns, lag=1, cost_model=cost_rate_model(config["costs"])
    )


# ---------------------------------------------------------------------------
# 事件路径
# ---------------------------------------------------------------------------


def _corporate_actions(config: dict, sessions: list[date]) -> dict[date, list]:
    """把 data 层的场景脚本翻译成按日索引的公司行动事件。

    这里产出的是 core 的 `Dividend`/`Split` 值对象——除权除息的**日期和
    数值**是业务事实，落在本仓库；它们对账本的作用是 core 的转移函数。
    """
    actions: dict[date, list] = {}
    for instrument_id, scenario in SCENARIOS.items():
        if scenario.dividend_at is not None:
            actions.setdefault(sessions[scenario.dividend_at], []).append(
                Dividend(instrument_id, scenario.dividend_per_share)
            )
        if scenario.split_at is not None:
            actions.setdefault(sessions[scenario.split_at], []).append(
                Split(instrument_id, scenario.split_ratio)
            )
    return actions


@dataclass(frozen=True)
class DayEvent:
    """回放到某一个交易日时，那天全部已知的事实。"""

    session: date
    bars: pd.DataFrame          # 该日全部标的的 bar，instrument_id 为索引
    targets: pd.Series          # 该日开盘应达到的目标权重
    actions: list               # 该日的公司行动（Dividend / Split）
    delistings: list[str]       # 该日退市、需要按回收率了结的标的


def _apply_corporate_actions(book: Book, event: DayEvent, *, dividend_tax_rate: float) -> tuple[Book, float]:
    """除息、除权，并按持股期限扣红利税。

    顺序是**先分红后送转**：A 股同日实施时，现金红利按送转**之前**的股数
    计算。红利税不是 core 的事——`apply_dividend` 没有 fee 参数（不像
    `apply_fill`），所以税只能由调用方在转移之后单独调整现金。这条差异
    记在 README 的"语义核对"一节。
    """
    account = book.account
    lots = dict(book.lots)
    tax_paid = 0.0

    for action in event.actions:
        if isinstance(action, Dividend):
            before = account.cash
            account, _entry = apply_dividend(account, action)
            gross = account.cash - before
            tax = max(gross, 0.0) * dividend_tax_rate
            account = AccountState(cash=account.cash - tax, positions=account.positions)
            tax_paid += tax
        else:
            account, _entry = apply_split(account, action)
            lots[action.symbol] = [
                (trade_date, quantity * action.ratio)
                for trade_date, quantity in lots.get(action.symbol, [])
            ]
    return Book(account=account, lots=MappingProxyType(lots)), tax_paid


def _liquidate_delistings(book: Book, event: DayEvent, *, recovery_rate: float) -> tuple[Book, float]:
    """退市了结：按最后收盘价的回收比例一次性卖出，不走二级市场，不收费用。

    回收后的单期收益由 `quant_core.timeseries.universe.delisting_return`
    给出（`recovery_rate - 1`），本项目不另写这条算术。
    """
    account = book.account
    lots = dict(book.lots)
    proceeds = 0.0
    for instrument_id in event.delistings:
        position = account.positions.get(instrument_id)
        if position is None or position.quantity == 0.0:
            lots.pop(instrument_id, None)
            continue
        last_close = float(event.bars.loc[instrument_id, "close"])
        price = last_close * (1.0 + delisting_return(recovery_rate=recovery_rate))
        account, _entry = apply_fill(account, Fill(instrument_id, -position.quantity, price), fee=0.0)
        proceeds += position.quantity * price
        lots.pop(instrument_id, None)
    return Book(account=account, lots=MappingProxyType(lots)), proceeds


def _consume_lots(lots: list[tuple[date, float]], quantity: float) -> list[tuple[date, float]]:
    """FIFO 消耗 `quantity` 股，返回剩余批次。"""
    remaining = quantity
    out: list[tuple[date, float]] = []
    for trade_date, held in lots:
        if remaining <= 0:
            out.append((trade_date, held))
            continue
        used = min(held, remaining)
        remaining -= used
        if held - used > 0:
            out.append((trade_date, held - used))
    return out


def make_transition(config: dict, calendar: np.ndarray):
    """一天的状态转移：公司行动 -> 退市了结 -> 开盘调仓 -> 收盘估值。

    公开（而不是 `_` 私有）是因为 tests/ 直接拿它跑手工构造的单日场景：
    "涨停那天买不进""T+1 没到不能卖"这类规则要能被单独证伪，
    而不是只在整段回测的汇总数字里间接体现。
    """
    rules = config["market_rules"]
    costs = config["costs"]
    lot_size = rules["lot_size"]
    tolerance = rules["limit_seal_tolerance"]
    settlement_days = rules["settlement_days"]
    minimum_value = rules["min_order_value"]
    slippage = costs["slippage_bps"] / 1e4
    dividend_tax_rate = config["corporate_actions"]["dividend_tax_rate"]
    recovery_rate = config["corporate_actions"]["delisting_recovery_rate"]

    def transition(book: Book, event: DayEvent) -> tuple[Book, dict]:
        book, dividend_tax = _apply_corporate_actions(
            book, event, dividend_tax_rate=dividend_tax_rate
        )
        book, _proceeds = _liquidate_delistings(book, event, recovery_rate=recovery_rate)

        open_prices = event.bars["open"].to_dict()
        equity_open = portfolio_equity(book.account, open_prices)
        account = book.account
        lots = dict(book.lots)
        charges = {
            "commission": 0.0,
            "transfer_fee": 0.0,
            "stamp_duty": 0.0,
            "slippage": 0.0,
            "dividend_tax": dividend_tax,
        }
        traded_value = 0.0
        blocked_sell: list[str] = []
        blocked_buy: list[str] = []
        unsettled: list[str] = []

        desired = {
            instrument_id: float(event.targets.get(instrument_id, 0.0)) * equity_open
            for instrument_id in event.bars.index
        }

        # --- 卖出先行：现金要先回来才能买 ---
        for instrument_id, target_value in desired.items():
            position = account.positions.get(instrument_id, Position(0.0, 0.0))
            if position.quantity <= 0:
                continue
            bar = event.bars.loc[instrument_id]
            price = float(bar["open"])
            reduce_value = position.quantity * price - target_value
            if reduce_value <= 0:
                continue
            if not bool(
                is_sellable(
                    np.array([price]),
                    down_limit=np.array([bar["down_limit"]]),
                    volume=np.array([bar["volume"]]),
                    tolerance=tolerance,
                )[0]
            ):
                blocked_sell.append(instrument_id)
                continue
            settled = sellable_quantity(
                lots.get(instrument_id, []),
                as_of=np.datetime64(event.session),
                settlement_days=settlement_days,
                sessions=calendar,
            )
            wanted = reduce_value / price
            quantity = min(wanted, settled)
            if quantity < wanted:
                unsettled.append(instrument_id)
            if quantity <= 0:
                continue
            # 清仓时允许卖出零股（A 股规则：买入必须整手，卖出可以不足一手），
            # 否则按手数向下取整。
            if quantity >= position.quantity:
                quantity = position.quantity
            else:
                quantity = float(round_to_lot(np.array([quantity]), lot_size)[0])
            if quantity <= 0:
                continue
            fill_price = price * (1.0 - slippage)
            notional = quantity * fill_price
            breakdown = _fee(notional, side="sell", costs=costs)
            fee = sum(breakdown.values())
            account, _entry = apply_fill(account, Fill(instrument_id, -quantity, fill_price), fee=fee)
            lots[instrument_id] = _consume_lots(lots.get(instrument_id, []), quantity)
            for key, value in breakdown.items():
                charges[key] += value
            # 滑点不是收上去的费用，是成交价相对基准价的让步；单列出来，
            # 否则"成本"这一栏会把两种不同性质的损耗混在一起。
            charges["slippage"] += quantity * price * slippage
            traded_value += notional

        # --- 再买入：只能用手里现有的现金 ---
        for instrument_id, target_value in desired.items():
            position = account.positions.get(instrument_id, Position(0.0, 0.0))
            bar = event.bars.loc[instrument_id]
            price = float(bar["open"])
            add_value = target_value - position.quantity * price
            if add_value <= 0:
                continue
            if not bool(
                is_buyable(
                    np.array([price]),
                    up_limit=np.array([bar["up_limit"]]),
                    volume=np.array([bar["volume"]]),
                    tolerance=tolerance,
                )[0]
            ):
                blocked_buy.append(instrument_id)
                continue
            fill_price = price * (1.0 + slippage)
            budget = min(add_value, account.cash)
            quantity = float(round_to_lot(np.array([budget / fill_price]), lot_size)[0])
            if quantity <= 0:
                continue
            notional = quantity * fill_price
            breakdown = _fee(notional, side="buy", costs=costs)
            while sum(breakdown.values()) + notional > account.cash and quantity > 0:
                quantity -= lot_size
                notional = quantity * fill_price
                breakdown = (
                    _fee(notional, side="buy", costs=costs)
                    if quantity > 0
                    else dict.fromkeys(("commission", "transfer_fee", "stamp_duty"), 0.0)
                )
            if quantity <= 0:
                continue
            if not bool(
                meets_minimum(
                    np.array([quantity]), np.array([fill_price]), minimum_value=minimum_value
                )[0]
            ):
                continue
            account, _entry = apply_fill(
                account, Fill(instrument_id, quantity, fill_price), fee=sum(breakdown.values())
            )
            lots.setdefault(instrument_id, []).append((event.session, quantity))
            for key, value in breakdown.items():
                charges[key] += value
            charges["slippage"] += quantity * price * slippage
            traded_value += notional

        book = Book(account=account, lots=MappingProxyType(lots))
        close_prices = event.bars["close"].to_dict()
        equity_close = portfolio_equity(account, close_prices)
        invested = sum(
            position.quantity * close_prices[symbol]
            for symbol, position in account.positions.items()
        )
        snapshot = {
            "trade_date": event.session,
            "equity": equity_close,
            "cash": account.cash,
            "invested_fraction": invested / equity_close if equity_close else 0.0,
            **charges,
            "trading_cost": charges["commission"] + charges["transfer_fee"] + charges["stamp_duty"],
            "cost": sum(charges.values()),
            "traded_value": traded_value,
            "blocked_sell": ",".join(sorted(blocked_sell)),
            "blocked_buy": ",".join(sorted(blocked_buy)),
            "unsettled_sell": ",".join(sorted(unsettled)),
            "n_positions": len(account.positions),
        }
        return book, snapshot

    return transition


def run_ledger(prepared: PreparedData, weights: pd.DataFrame, config: dict) -> LedgerResult:
    """现实路径：逐日事件回放，账本、规则和公司行动全部落地。"""
    sessions = prepared.sessions
    calendar = _padded_calendar(sessions)
    actions = _corporate_actions(config, sessions)
    bars_by_session = {
        session: group.set_index("instrument_id")
        for session, group in prepared.bars.groupby("trade_date", sort=True)
    }
    delist_by_session: dict[date, list[str]] = {}
    for instrument_id, delist_date in prepared.delisting_dates.items():
        # 最后一个有行情的交易日了结：退市当日已经没有行情可用来定价。
        index = sessions.index(delist_date)
        delist_by_session.setdefault(sessions[index - 1], []).append(instrument_id)

    events = [
        DayEvent(
            session=session,
            bars=bars_by_session[session],
            targets=weights.loc[pd.Timestamp(session)],
            actions=actions.get(session, []),
            delistings=delist_by_session.get(session, []),
        )
        for session in sessions
    ]

    initial = Book(
        account=AccountState(cash=config["sample"]["initial_aum"], positions=MappingProxyType({})),
        lots=MappingProxyType({}),
    )
    _final, snapshots = fold_events(initial, events, make_transition(config, calendar))

    daily = pd.DataFrame.from_records(snapshots)
    daily["net_return"] = daily["equity"].pct_change().fillna(0.0)
    daily["nav"] = daily["equity"] / config["sample"]["initial_aum"]
    daily["turnover"] = daily["traded_value"] / daily["equity"].shift(1).fillna(
        config["sample"]["initial_aum"]
    ) / 2.0
    audit = daily[
        ["trade_date", "cash", "invested_fraction", "commission", "transfer_fee",
         "stamp_duty", "slippage", "dividend_tax", "trading_cost", "cost",
         "traded_value", "blocked_buy", "blocked_sell", "unsettled_sell", "n_positions"]
    ]
    return LedgerResult(daily=daily, audit=audit)


def _padded_calendar(sessions: list[date]) -> np.ndarray:
    """样本日历 + 若干个占位交易日，见 `_CALENDAR_PADDING_SESSIONS` 的说明。"""
    extra = pd.bdate_range(
        pd.Timestamp(sessions[-1]) + pd.Timedelta(days=1), periods=_CALENDAR_PADDING_SESSIONS
    )
    return np.array([np.datetime64(s) for s in sessions] + [np.datetime64(s.date()) for s in extra])


def reconcile(vectorized_nav: pd.Series, ledger_nav: pd.Series, *, tolerance: float):
    """两条路径的净值差额。差额本身就是研究结论的一部分，不是要压到 0 的误差。"""
    aligned_ledger = pd.Series(ledger_nav.to_numpy(), index=vectorized_nav.index)
    result = reconcile_vectorized_and_event_results(
        vectorized_nav, aligned_ledger, tolerance=tolerance
    )
    table = compare_paths(vectorized_nav, aligned_ledger, normalize=True)
    table.columns = ["vectorized", "ledger"]
    return result, table
