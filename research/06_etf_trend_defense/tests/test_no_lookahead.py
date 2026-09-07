"""未来函数测试：给定数据集之外的未来数据，不应该改变过去某个决策时点
算出来的目标。测试覆盖 strategy-project-conventions.md 第 8 节测试优先级
第 1 条。
"""

from __future__ import annotations

import sys
import unittest
from datetime import date, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data import decision_calendar, generate_synthetic_raw_bars, prepare_data, sessions_between
from strategy import generate_targets

UNIVERSE = [
    {"instrument_id": "A", "asset_class": "equity"},
    {"instrument_id": "B", "asset_class": "equity"},
    {"instrument_id": "C", "asset_class": "gold"},
]


def _targets_for(end_date: date):
    sessions = sessions_between(date(2026, 1, 5), end_date)
    raw = generate_synthetic_raw_bars(UNIVERSE, sessions, seed=1)
    decisions = decision_calendar(sessions, every_sessions=5, decision_time=time(9, 0))
    prepared = prepare_data(raw, decisions=decisions)
    return generate_targets(
        prepared, decisions=decisions, lookback_sessions=10, absolute_trend_threshold=0.0, top_n=1
    )


class TestNoLookahead(unittest.TestCase):
    def test_extending_the_sample_does_not_change_earlier_targets(self):
        short_targets = _targets_for(date(2026, 4, 30))
        long_targets = _targets_for(date(2026, 6, 30))

        common_decisions = set(short_targets["decision_at"]) & set(long_targets["decision_at"])
        self.assertGreater(len(common_decisions), 0)

        short_by_decision = {d: g for d, g in short_targets.groupby("decision_at")}
        long_by_decision = {d: g for d, g in long_targets.groupby("decision_at")}
        for decision_at in common_decisions:
            short_row = short_by_decision[decision_at].set_index("instrument_id")["target_weight"].sort_index()
            long_row = long_by_decision[decision_at].set_index("instrument_id")["target_weight"].sort_index()
            self.assertTrue(short_row.equals(long_row), f"{decision_at} 的目标因为延长样本而变了")

    def test_visible_as_of_excludes_same_session_close(self):
        from datetime import datetime, timedelta, timezone

        from data import visible_as_of

        sessions = sessions_between(date(2026, 1, 5), date(2026, 3, 31))
        raw = generate_synthetic_raw_bars(UNIVERSE, sessions, seed=1)
        cst = timezone(timedelta(hours=8))
        session = sessions[20]
        decision_at = datetime.combine(session, time(9, 0), tzinfo=cst)
        visible = visible_as_of(raw, decision_at)
        self.assertTrue((visible["trade_date"] < session).all())


if __name__ == "__main__":
    unittest.main()
