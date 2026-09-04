"""账本测试：守恒恒等式与 T+N。这些跟策略无关，任何账本都必须通过。"""

from __future__ import annotations

import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from account.config import DEFAULT  # noqa: E402
from account.ledger import Fill, Ledger, apply_fill, check_conservation  # noqa: E402

CENT = DEFAULT.rules.cash_precision
SESSIONS = [date(2026, 3, d) for d in (2, 3, 4, 5, 6)]


def _buy(ledger, day, qty=1000, price="10.00"):
    gross = Decimal(price) * qty
    return apply_fill(
        ledger,
        Fill("600000.SH", "buy", qty, Decimal(price), gross * Decimal("0.0008"), day),
        cash_precision=CENT,
    )


class TestLedger(unittest.TestCase):
    def test_cash_conservation_holds_after_round_trip(self):
        ledger = Ledger.opening(Decimal("100000.00"))
        ledger = _buy(ledger, SESSIONS[0])
        ledger = apply_fill(
            ledger,
            Fill("600000.SH", "sell", 1000, Decimal("11.00"), Decimal("14.30"), SESSIONS[2]),
            cash_precision=CENT,
        )
        check_conservation(ledger, cash_precision=CENT)
        assert ledger.quantity("600000.SH") == 0
        assert ledger.realized_pnl > 0


    def test_no_fill_means_no_change(self):
        opening = Ledger.opening(Decimal("100000.00"))
        check_conservation(opening, cash_precision=CENT)
        assert opening.cash == Decimal("100000.00")
        assert opening.equity({}) == Decimal("100000.00")


    def test_apply_fill_does_not_mutate_input(self):
        before = Ledger.opening(Decimal("100000.00"))
        after = _buy(before, SESSIONS[0])
        assert before.cash == Decimal("100000.00")
        assert before.fills == ()
        assert after.cash < before.cash


    def test_t_plus_one_blocks_same_day_sale(self):
        ledger = _buy(Ledger.opening(Decimal("100000.00")), SESSIONS[1])
        same_day = ledger.sellable_quantity(
            "600000.SH", as_of=SESSIONS[1], sessions=SESSIONS, settlement_sessions=1
        )
        next_day = ledger.sellable_quantity(
            "600000.SH", as_of=SESSIONS[2], sessions=SESSIONS, settlement_sessions=1
        )
        assert same_day == 0
        assert next_day == 1000


    def test_oversell_raises(self):
        ledger = _buy(Ledger.opening(Decimal("100000.00")), SESSIONS[0])
        try:
            apply_fill(
                ledger,
                Fill("600000.SH", "sell", 2000, Decimal("10.00"), Decimal("0"), SESSIONS[2]),
                cash_precision=CENT,
            )
        except ValueError:
            return
        raise AssertionError("卖出超过持仓应当抛异常，而不是静默截断")

if __name__ == "__main__":
    unittest.main()
