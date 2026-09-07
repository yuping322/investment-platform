"""现金防守场景测试：对应 docs/profit_objectives/06_etf_trend_defense.md
的 H1（绝对趋势过滤能降低大回撤）。当持仓标的的绝对趋势翻负、且没有
其他标的顶上时，下一个决策必须产生空目标（不持有任何风险资产），
backtest 对应的那一段收益必须精确是 0（没有持仓，也没有现金收益）。

延续 test_hand_computed_sample.py 的手写价格路径手法：X 连续上涨后反转
下跌，Y 全程持平（永远过不了绝对趋势阈值，也永远不会在 X 翻负后顶上来）。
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
# 25 个交易日：足够 X 先涨后跌，且跌势能被 lookback=3 的动量窗口捕捉到。
SESSIONS = sessions_between(date(2026, 1, 5), date(2026, 2, 6))


def _raw_bars() -> pd.DataFrame:
    rows = []
    x_price, y_price = 10.0, 10.0
    for idx, session in enumerate(SESSIONS):
        if idx > 0:
            x_price = round(x_price * (1.02 if idx < 12 else 0.97), 6)
        for instrument_id, close in (("X", x_price), ("Y", y_price)):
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


class TestCashDefense(unittest.TestCase):
    def test_trend_reversal_produces_empty_target_and_zero_return(self):
        raw = _raw_bars()
        decisions = decision_calendar(SESSIONS, every_sessions=5, decision_time=time(9, 0))
        prepared = prepare_data(raw, decisions=decisions)
        targets = generate_targets(
            prepared, decisions=decisions, lookback_sessions=3, absolute_trend_threshold=0.0, top_n=1
        )

        # session 5：X 处于上涨段，应该建仓。
        day5 = decisions[1]
        self.assertEqual(day5.date(), SESSIONS[5])
        rows5 = targets[targets["decision_at"] == day5]
        self.assertEqual(set(rows5["instrument_id"]), {"X"})

        # session 15：X 的动量窗口已经完全落入下跌段（12 起下跌，窗口=3，
        # session15 用的是 close[14]-close[11]，两端都在下跌段），Y 恒为 0
        # 也过不了阈值——目标必须为空。
        day15 = decisions[3]
        self.assertEqual(day15.date(), SESSIONS[15])
        rows15 = targets[targets["decision_at"] == day15]
        self.assertEqual(len(rows15), 0, "趋势翻负后目标必须为空（现金防守）")

        result = run_backtest(
            targets,
            prepared,
            SESSIONS,
            decisions=decisions,
            initial_aum=1_000_000.0,
            commission_bps=0.0,
            stamp_duty_bps=0.0,
            adv_window=10_000,
            vol_window=3,
        )
        daily = result.daily.set_index("trade_date")

        # session 16（day15 收盘调仓生效后的第一个交易日）：持仓已经清空，
        # 当天收益必须精确是 0——不是"接近 0"，是没有任何标的贡献收益。
        self.assertEqual(daily.loc[SESSIONS[16], "gross_return"], 0.0)


if __name__ == "__main__":
    unittest.main()
