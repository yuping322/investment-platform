"""未来函数测试：信号只能看到 decision_at 之前发布的数据。

这是整个骨架最重要的一个测试。回测好看而实盘不复现，绝大多数是这里出的问题。
"""

from __future__ import annotations

import sys
import unittest
from datetime import date, datetime, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from account.data import CST, generate_bars, sessions_between, visible_bars  # noqa: E402

SESSIONS = sessions_between(date(2026, 1, 1), date(2026, 3, 31))
BARS = generate_bars(["A", "B", "C"], SESSIONS)


class TestNoLookahead(unittest.TestCase):
    def test_visible_bars_excludes_same_day_close(self):
        """开盘前决策时，当日收盘价还没发布，必须看不到。"""
        session = SESSIONS[30]
        decision_at = datetime.combine(session, time(9, 0), tzinfo=CST)
        visible = visible_bars(BARS, decision_at)
        assert all(bar.trade_date < session for bar in visible)


    def test_visible_bars_includes_yesterday(self):
        session, previous = SESSIONS[30], SESSIONS[29]
        decision_at = datetime.combine(session, time(9, 0), tzinfo=CST)
        dates = {bar.trade_date for bar in visible_bars(BARS, decision_at)}
        assert previous in dates


    def test_visibility_is_monotonic(self):
        """时间往后走，可见数据只增不减。"""
        counts = [
            len(visible_bars(BARS, datetime.combine(s, time(9, 0), tzinfo=CST)))
            for s in SESSIONS[10:40]
        ]
        assert counts == sorted(counts)


    def test_every_bar_has_known_at_after_trade_date(self):
        """约定 1：known_at 不得早于事实发生时间。"""
        for bar in BARS:
            assert bar.known_at.date() >= bar.trade_date

if __name__ == "__main__":
    unittest.main()
