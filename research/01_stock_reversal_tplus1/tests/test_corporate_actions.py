"""分红、送转、退市：账本口径能被单独证伪。

状态转移全部由 `quant_core.accounting` 做；这里证的是本项目把 A 股的业务
口径接对了——红利税、送转对成本价和批次的影响、退市按回收率了结。
"""

from __future__ import annotations

import unittest

from _fixtures import CALENDAR, SESSIONS, book, config, event
from quant_core.accounting.types import Dividend, Position, Split

from backtest import make_transition

FLAT = {"open": 10.0, "close": 10.0, "up_limit": 11.0, "down_limit": 9.0, "volume": 1.0e7}


class TestDividend(unittest.TestCase):
    def test_cash_dividend_lands_net_of_tax_and_leaves_the_position_alone(self):
        """每股 0.30、持股 10000 股 -> 毛 3000 元，按 20% 扣税后净 2400 元。

        `quant_core.accounting.apply_dividend` 只做"现金 += 股数 x 每股金额"，
        股数和成本价都不动；红利税是本项目在转移之后自己扣的。
        """
        held = {"600000.SH": Position(10_000.0, 9.0)}
        lots = {"600000.SH": [(SESSIONS[0], 10_000.0)]}
        day = event(
            SESSIONS[1], {"600000.SH": FLAT}, {"600000.SH": 1.0},
            actions=[Dividend("600000.SH", 0.30)],
        )
        # 目标权重设成"维持当前市值"，避免调仓干扰这条断言。
        day.targets["600000.SH"] = 10_000.0 * 10.0 / (10_000.0 * 10.0 + 2_400.0)
        new_book, snapshot = make_transition(config(), CALENDAR)(book(0.0, held, lots), day)

        self.assertAlmostEqual(new_book.account.positions["600000.SH"].avg_cost, 9.0)
        self.assertAlmostEqual(new_book.account.positions["600000.SH"].quantity, 10_000.0)
        self.assertGreaterEqual(snapshot["cost"], 600.0)  # 3000 x 20% 的红利税

    def test_dividend_tax_is_the_only_reason_cash_is_below_the_gross_amount(self):
        """不调仓的那一天，现金增量正好是税后红利。"""
        held = {"600000.SH": Position(10_000.0, 9.0)}
        lots = {"600000.SH": [(SESSIONS[0], 10_000.0)]}
        # 目标 = 当前持仓市值 / 除息后总权益，等于"什么都不做"。
        equity = 10_000.0 * 10.0 + 2_400.0
        day = event(
            SESSIONS[1], {"600000.SH": FLAT}, {"600000.SH": 100_000.0 / equity},
            actions=[Dividend("600000.SH", 0.30)],
        )
        new_book, _ = make_transition(config(), CALENDAR)(book(0.0, held, lots), day)

        self.assertAlmostEqual(new_book.account.cash, 2_400.0, places=6)


class TestSplit(unittest.TestCase):
    def test_split_conserves_cost_basis_and_rescales_the_settlement_lots(self):
        """10 转 5（ratio=1.5）：股数 x1.5、成本价 /1.5、总成本不变。

        批次也必须同比例放大，否则 T+1 的可卖数量会和实际持股对不上——
        core 的 `apply_split` 只管账户，批次是调用方的簿记。
        """
        held = {"300750.SZ": Position(1_000.0, 150.0)}
        lots = {"300750.SZ": [(SESSIONS[0], 1_000.0)]}
        bar = {"open": 100.0, "close": 100.0, "up_limit": 120.0, "down_limit": 80.0,
               "volume": 1.0e7}
        day = event(
            SESSIONS[1], {"300750.SZ": bar}, {"300750.SZ": 1.0},
            actions=[Split("300750.SZ", 1.5)],
        )
        new_book, _ = make_transition(config(), CALENDAR)(book(0.0, held, lots), day)

        position = new_book.account.positions["300750.SZ"]
        self.assertAlmostEqual(position.quantity, 1_500.0)
        self.assertAlmostEqual(position.avg_cost, 100.0)
        self.assertAlmostEqual(position.quantity * position.avg_cost, 150_000.0)
        self.assertEqual(new_book.lots["300750.SZ"], [(SESSIONS[0], 1_500.0)])

    def test_dividend_is_applied_before_the_split(self):
        """同日除息除权：现金红利按**送转前**的股数算。

        1000 股、每股 0.30、同日 10 转 5 -> 毛红利 300 元（不是 450 元）。
        """
        held = {"300750.SZ": Position(1_000.0, 150.0)}
        lots = {"300750.SZ": [(SESSIONS[0], 1_000.0)]}
        bar = {"open": 100.0, "close": 100.0, "up_limit": 120.0, "down_limit": 80.0,
               "volume": 1.0e7}
        day = event(
            SESSIONS[1], {"300750.SZ": bar}, {"300750.SZ": 1.0},
            actions=[Dividend("300750.SZ", 0.30), Split("300750.SZ", 1.5)],
        )
        new_book, _ = make_transition(config(), CALENDAR)(book(0.0, held, lots), day)

        self.assertAlmostEqual(new_book.account.cash, 300.0 * 0.8, places=6)


class TestDelisting(unittest.TestCase):
    def test_delisting_liquidates_at_the_recovery_rate(self):
        """退市：按最后收盘价的 35% 一次性了结，仓位和批次一起清掉。"""
        held = {"600007.SH": Position(10_000.0, 8.0)}
        lots = {"600007.SH": [(SESSIONS[0], 10_000.0)]}
        halted = {**FLAT, "volume": 0.0}
        day = event(
            SESSIONS[1], {"600007.SH": halted}, {"600007.SH": 0.0}, delistings=["600007.SH"]
        )
        new_book, _ = make_transition(config(), CALENDAR)(book(0.0, held, lots), day)

        self.assertNotIn("600007.SH", new_book.account.positions)
        self.assertNotIn("600007.SH", new_book.lots)
        self.assertAlmostEqual(new_book.account.cash, 10_000.0 * 10.0 * 0.35, places=6)

    def test_delisting_beats_suspension(self):
        """停牌卖不掉的仓位，退市那天照样了结——退市不走二级市场。

        这是 3 日持有期的策略被退市套住的唯一现实路径：买入后停牌，
        停到退市。如果了结这一步也去问 `is_sellable`，仓位会永远留在账上。
        """
        held = {"600007.SH": Position(10_000.0, 8.0)}
        lots = {"600007.SH": [(SESSIONS[0], 10_000.0)]}
        halted = {**FLAT, "volume": 0.0}
        transition = make_transition(config(), CALENDAR)

        stuck, snapshot = transition(book(0.0, held, lots), event(
            SESSIONS[1], {"600007.SH": halted}, {"600007.SH": 0.0}
        ))
        self.assertEqual(snapshot["blocked_sell"], "600007.SH")
        self.assertEqual(stuck.account.positions["600007.SH"].quantity, 10_000.0)

        cleared, _ = transition(stuck, event(
            SESSIONS[2], {"600007.SH": halted}, {"600007.SH": 0.0}, delistings=["600007.SH"]
        ))
        self.assertEqual(cleared.account.positions, {})


if __name__ == "__main__":
    unittest.main()
