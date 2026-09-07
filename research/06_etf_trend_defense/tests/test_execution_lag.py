"""effective_from 不早于 decision_at，且符合项目声明的成交延迟。测试覆盖
strategy-project-conventions.md 第 8 节测试优先级第 2 条。

本项目的理想化 MOC 假设（见 strategy.py 说明）：`effective_from` 跟
`decision_at` 是同一个交易日，但更晚（决策在盘前，成交在收盘）——不是
"次日执行"，这里直接断言这个具体约定，而不是断言一个泛化的"晚 N 天"。
"""

from __future__ import annotations

import sys
import unittest
from datetime import date, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data import decision_calendar, generate_synthetic_raw_bars, prepare_data, sessions_between
from strategy import EXECUTION_TIME, generate_targets

UNIVERSE = [
    {"instrument_id": "A", "asset_class": "equity"},
    {"instrument_id": "B", "asset_class": "equity"},
]


class TestExecutionLag(unittest.TestCase):
    def test_effective_from_is_same_session_but_strictly_later_than_decision_at(self):
        sessions = sessions_between(date(2026, 1, 5), date(2026, 6, 30))
        raw = generate_synthetic_raw_bars(UNIVERSE, sessions, seed=1)
        decisions = decision_calendar(sessions, every_sessions=5, decision_time=time(9, 0))
        prepared = prepare_data(raw, decisions=decisions)
        targets = generate_targets(
            prepared, decisions=decisions, lookback_sessions=10, absolute_trend_threshold=0.0, top_n=1
        )
        self.assertGreater(len(targets), 0)
        for _, row in targets.iterrows():
            self.assertGreater(row["effective_from"], row["decision_at"])
            self.assertEqual(row["effective_from"].date(), row["decision_at"].date())
            self.assertEqual(row["effective_from"].time(), EXECUTION_TIME)


if __name__ == "__main__":
    unittest.main()
