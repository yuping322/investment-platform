"""A 股交易规则的组合场景：每一条规则单独能被证伪。

覆盖 docs/profit_objectives/01 第 5 节点时重点里的执行侧事实：T+1、涨跌停、
停牌、手数、单笔下限、现金约束，以及它们**同时**出现时的相互作用。

判定全部由 quant-core 的 `market_rules` 做，规则取值由本项目传入；
这些测试证的是"我们把取值传对了、并且按 core 的回答行动了"。
"""

from __future__ import annotations

import unittest

from _fixtures import CALENDAR, SESSIONS, book, config, event
from quant_core.accounting.types import Position

from backtest import make_transition

NORMAL = {"open": 10.0, "close": 10.0, "up_limit": 11.0, "down_limit": 9.0, "volume": 1.0e7}


class TestTradabilityRules(unittest.TestCase):
    def transition(self, **overrides):
        return make_transition(config(**overrides), CALENDAR)

    def test_limit_up_blocks_a_buy(self):
        """一字涨停：想买买不进，现金原封不动，摩擦被记录下来。"""
        sealed = {**NORMAL, "open": 11.0, "close": 11.0}
        day = event(SESSIONS[1], {"600000.SH": sealed}, {"600000.SH": 0.5})
        new_book, snapshot = self.transition()(book(1_000_000.0), day)

        self.assertEqual(snapshot["blocked_buy"], "600000.SH")
        self.assertEqual(new_book.account.positions, {})
        self.assertEqual(new_book.account.cash, 1_000_000.0)

    def test_limit_down_blocks_a_sell(self):
        """一字跌停：持仓卖不掉，仓位原样留到下一天。"""
        sealed = {**NORMAL, "open": 9.0, "close": 9.0}
        held = {"600000.SH": Position(10_000.0, 10.0)}
        lots = {"600000.SH": [(SESSIONS[0], 10_000.0)]}
        day = event(SESSIONS[1], {"600000.SH": sealed}, {"600000.SH": 0.0})
        new_book, snapshot = self.transition()(book(0.0, held, lots), day)

        self.assertEqual(snapshot["blocked_sell"], "600000.SH")
        self.assertEqual(new_book.account.positions["600000.SH"].quantity, 10_000.0)

    def test_suspension_blocks_both_sides(self):
        """停牌（volume=0）：买卖都不成立，即使价格离涨跌停很远。"""
        halted = {**NORMAL, "volume": 0.0}
        held = {"000001.SZ": Position(5_000.0, 10.0)}
        lots = {"000001.SZ": [(SESSIONS[0], 5_000.0)]}
        buy_day = event(SESSIONS[1], {"600000.SH": halted}, {"600000.SH": 0.5})
        sell_day = event(SESSIONS[1], {"000001.SZ": halted}, {"000001.SZ": 0.0})

        _, buy_snapshot = self.transition()(book(1_000_000.0), buy_day)
        after_sell, sell_snapshot = self.transition()(book(0.0, held, lots), sell_day)

        self.assertEqual(buy_snapshot["blocked_buy"], "600000.SH")
        self.assertEqual(sell_snapshot["blocked_sell"], "000001.SZ")
        self.assertEqual(after_sell.account.positions["000001.SZ"].quantity, 5_000.0)

    def test_seal_tolerance_band_is_the_configured_one(self):
        """距涨停 0.1% 以内算封板，超出就不算——阈值来自 config，不是 core 内置。"""
        just_inside = {**NORMAL, "open": 10.995}   # 距 11.00 只差 0.045%
        just_outside = {**NORMAL, "open": 10.95}   # 距 11.00 差 0.45%
        inside_day = event(SESSIONS[1], {"600000.SH": just_inside}, {"600000.SH": 0.5})
        outside_day = event(SESSIONS[1], {"600000.SH": just_outside}, {"600000.SH": 0.5})

        _, inside = self.transition()(book(1_000_000.0), inside_day)
        after, outside = self.transition()(book(1_000_000.0), outside_day)

        self.assertEqual(inside["blocked_buy"], "600000.SH")
        self.assertEqual(outside["blocked_buy"], "")
        self.assertGreater(after.account.positions["600000.SH"].quantity, 0.0)


class TestSettlementAndSizing(unittest.TestCase):
    def transition(self, **overrides):
        return make_transition(config(**overrides), CALENDAR)

    def test_t_plus_one_blocks_a_same_day_sell(self):
        """当天买入的份额当天不可卖：T+1。"""
        held = {"600000.SH": Position(10_000.0, 10.0)}
        lots = {"600000.SH": [(SESSIONS[1], 10_000.0)]}  # 就是今天买的
        day = event(SESSIONS[1], {"600000.SH": NORMAL}, {"600000.SH": 0.0})
        new_book, snapshot = self.transition()(book(0.0, held, lots), day)

        self.assertEqual(snapshot["unsettled_sell"], "600000.SH")
        self.assertEqual(new_book.account.positions["600000.SH"].quantity, 10_000.0)

    def test_t_plus_one_releases_across_the_month_end_weekend(self):
        """3/29（周五）买入，下一个交易日是 4/1（周一）——T+1 是"下一个
        **交易日**"，不是"下一个自然日"，跨过月末周末照样成立。"""
        held = {"600000.SH": Position(10_000.0, 10.0)}
        lots = {"600000.SH": [(SESSIONS[4], 10_000.0)]}  # 2024-03-29 周五
        friday = event(SESSIONS[4], {"600000.SH": NORMAL}, {"600000.SH": 0.0})
        monday = event(SESSIONS[5], {"600000.SH": NORMAL}, {"600000.SH": 0.0})

        still_held, friday_snapshot = self.transition()(book(0.0, held, lots), friday)
        sold, monday_snapshot = self.transition()(book(0.0, held, lots), monday)

        self.assertEqual(friday_snapshot["unsettled_sell"], "600000.SH")
        self.assertEqual(still_held.account.positions["600000.SH"].quantity, 10_000.0)
        self.assertEqual(monday_snapshot["unsettled_sell"], "")
        self.assertNotIn("600000.SH", sold.account.positions)

    def test_partial_settlement_sells_only_the_settled_lot(self):
        """两批建仓、只有先建的那批结算：卖出量以已结算部分为上限。"""
        held = {"600000.SH": Position(15_000.0, 10.0)}
        lots = {"600000.SH": [(SESSIONS[0], 10_000.0), (SESSIONS[1], 5_000.0)]}
        day = event(SESSIONS[1], {"600000.SH": NORMAL}, {"600000.SH": 0.0})
        new_book, snapshot = self.transition()(book(0.0, held, lots), day)

        self.assertEqual(snapshot["unsettled_sell"], "600000.SH")
        self.assertEqual(new_book.account.positions["600000.SH"].quantity, 5_000.0)
        self.assertEqual(new_book.lots["600000.SH"], [(SESSIONS[1], 5_000.0)])

    def test_buys_round_down_to_whole_lots(self):
        """买入必须是 100 股整数倍，且向下取整——不能因为取整超出预算。"""
        day = event(SESSIONS[1], {"600000.SH": NORMAL}, {"600000.SH": 1.0})
        new_book, _ = self.transition()(book(123_456.0), day)

        quantity = new_book.account.positions["600000.SH"].quantity
        self.assertEqual(quantity % 100, 0.0)
        self.assertLessEqual(quantity * 10.0, 123_456.0)

    def test_odd_lot_can_be_sold_in_full(self):
        """卖出可以不足一手：送转来的零股必须能一次清掉，否则会永远留在账上。"""
        held = {"300750.SZ": Position(150.0, 100.0)}
        lots = {"300750.SZ": [(SESSIONS[0], 150.0)]}
        bar = {"open": 100.0, "close": 100.0, "up_limit": 120.0, "down_limit": 80.0,
               "volume": 1.0e7}
        day = event(SESSIONS[1], {"300750.SZ": bar}, {"300750.SZ": 0.0})
        new_book, _ = self.transition()(book(0.0, held, lots), day)

        self.assertNotIn("300750.SZ", new_book.account.positions)

    def test_order_below_minimum_value_is_not_placed(self):
        """低于单笔金额下限的委托直接不下——不是下了然后忽略。"""
        day = event(SESSIONS[1], {"600000.SH": NORMAL}, {"600000.SH": 0.004})
        new_book, _ = self.transition()(book(1_000_000.0), day)

        self.assertEqual(new_book.account.positions, {})

    def test_buy_is_capped_by_cash_including_fees(self):
        """现金约束含费用：不许出现负现金。"""
        day = event(SESSIONS[1], {"600000.SH": NORMAL}, {"600000.SH": 1.0})
        new_book, _ = self.transition()(book(100_000.0), day)

        self.assertGreaterEqual(new_book.account.cash, 0.0)
        spent = 100_000.0 - new_book.account.cash
        self.assertLessEqual(new_book.account.positions["600000.SH"].quantity * 10.0, spent)


class TestFees(unittest.TestCase):
    def test_minimum_commission_applies_to_a_small_order(self):
        """佣金下限：小单按 5 元收，不按万分之 2.5 收。"""
        transition = make_transition(config(), CALENDAR)
        day = event(SESSIONS[1], {"600000.SH": NORMAL}, {"600000.SH": 0.006})
        new_book, snapshot = transition(book(1_000_000.0), day)

        notional = new_book.account.positions["600000.SH"].quantity * 10.0
        self.assertLess(notional * 2.5 / 1e4, 5.0)          # 按费率算不到 5 元
        self.assertAlmostEqual(snapshot["cost"], 5.0 + notional * 0.1 / 1e4, places=6)

    def test_stamp_duty_is_charged_on_the_sell_side_only(self):
        """印花税只在卖出方——同样金额的买和卖，费用差正好是印花税。"""
        transition = make_transition(config(), CALENDAR)
        buy_day = event(SESSIONS[1], {"600000.SH": NORMAL}, {"600000.SH": 0.1})
        after_buy, buy_snapshot = transition(book(1_000_000.0), buy_day)

        quantity = after_buy.account.positions["600000.SH"].quantity
        lots = {"600000.SH": [(SESSIONS[0], quantity)]}
        sell_day = event(SESSIONS[1], {"600000.SH": NORMAL}, {"600000.SH": 0.0})
        _, sell_snapshot = transition(
            book(0.0, {"600000.SH": after_buy.account.positions["600000.SH"]}, lots), sell_day
        )

        notional = quantity * 10.0
        self.assertAlmostEqual(
            sell_snapshot["cost"] - buy_snapshot["cost"], notional * 5.0 / 1e4, places=6
        )


class TestCashPosition(unittest.TestCase):
    def test_unfilled_target_stays_in_cash(self):
        """目标权重之和小于 1 时，差额就是现金——不补仓、不加杠杆。"""
        transition = make_transition(config(), CALENDAR)
        day = event(SESSIONS[1], {"600000.SH": NORMAL}, {"600000.SH": 0.25})
        new_book, snapshot = transition(book(1_000_000.0), day)

        self.assertAlmostEqual(snapshot["invested_fraction"], 0.25, places=2)
        self.assertGreater(new_book.account.cash, 700_000.0)


if __name__ == "__main__":
    unittest.main()
