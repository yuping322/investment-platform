"""一个小型手算样本，目标和收益都手工算出预期值再断言。覆盖
strategy-project-conventions.md 第 8 节测试优先级第 5 条。

构造两个标的：A 每天精确上涨 2%（复利），B 全程持平（动量恒为 0，过不了
"必须 > 0"的绝对趋势阈值）。lookback=3 时，第一个有效决策落在 session
index 5（可见 session 0..4 共 5 根 bar，`>= lookback+1=4` 满足）：

    momentum = close[4] - close[1]，score = close[4]/close[1] - 1

A 是纯 2%/天复利，所以不管取哪一段窗口，score 都精确等于
``1.02**window - 1``；B 恒为 0，被阈值挡在门外。于是 session 5 的目标
应该精确是 ``{"A": 1.0}``。

cost 在这个测试里配成精确 0（同 test_zero_cost_and_determinism.py 的做法），
这样 backtest 的净值路径可以纯靠"A 每天涨 2%"手算：session 5 还没建仓，
当天收益 0；session 6 开始持有 A，当天净收益精确是 2%。
"""

from __future__ import annotations

import sys
import unittest
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

from backtest import run_backtest
from data import decision_calendar, prepare_data, sessions_between
from strategy import generate_targets

CST = timezone(timedelta(hours=8))
SESSIONS = sessions_between(date(2026, 1, 5), date(2026, 1, 16))  # 10 个交易日


def _raw_bars() -> pd.DataFrame:
    rows = []
    for idx, session in enumerate(SESSIONS):
        a_close = round(10.0 * (1.02**idx), 10)
        for instrument_id, close in (("A", a_close), ("B", 10.0)):
            rows.append(
                {
                    "trade_date": session,
                    "instrument_id": instrument_id,
                    "known_at": datetime.combine(session, time(18, 0), tzinfo=CST),
                    "open": close,
                    "high": close,
                    "low": close,
                    "close": close,
                    "volume": 2_000_000.0,
                    "amount": close * 2_000_000.0,
                }
            )
    return pd.DataFrame(rows)


class TestHandComputedSample(unittest.TestCase):
    def test_target_and_returns_match_hand_calculation(self):
        raw = _raw_bars()
        decisions = decision_calendar(SESSIONS, every_sessions=5, decision_time=time(9, 0))
        self.assertEqual(decisions[0].date(), SESSIONS[0])
        self.assertEqual(decisions[1].date(), SESSIONS[5])

        prepared = prepare_data(raw, decisions=decisions)
        targets = generate_targets(
            prepared, decisions=decisions, lookback_sessions=3, absolute_trend_threshold=0.0, top_n=1
        )

        # session 0 没有任何可见历史（见 data.prepare_data 的说明），
        # strategy 对空历史一样按"没有幸存者"处理——第一次真正产生目标的
        # 决策是 session 5。
        session5_rows = targets[targets["decision_at"] == decisions[1]]
        self.assertEqual(len(session5_rows), 1)
        row = session5_rows.iloc[0]
        self.assertEqual(row["instrument_id"], "A")
        self.assertAlmostEqual(row["target_weight"], 1.0, places=12)
        self.assertEqual(row["effective_from"], datetime.combine(SESSIONS[5], time(15, 0), tzinfo=CST))

        result = run_backtest(
            targets,
            prepared,
            SESSIONS,
            decisions=decisions,
            initial_aum=1_000_000.0,
            commission_bps=0.0,
            stamp_duty_bps=0.0,
            adv_window=10_000,  # 保证 ADV 永远凑不够窗口，冲击成本项恒为 0
            vol_window=3,
        )
        daily = result.daily.set_index("trade_date")

        self.assertEqual(daily.loc[SESSIONS[5], "cost"], 0.0)
        self.assertAlmostEqual(daily.loc[SESSIONS[5], "gross_return"], 0.0, places=12)
        self.assertAlmostEqual(daily.loc[SESSIONS[5], "nav"], 1_000_000.0, places=6)

        self.assertAlmostEqual(daily.loc[SESSIONS[6], "gross_return"], 0.02, places=10)
        self.assertAlmostEqual(daily.loc[SESSIONS[6], "net_return"], 0.02, places=10)
        self.assertAlmostEqual(daily.loc[SESSIONS[6], "nav"], 1_000_000.0 * 1.02, places=4)


if __name__ == "__main__":
    unittest.main()
