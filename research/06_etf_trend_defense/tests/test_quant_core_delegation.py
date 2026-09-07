"""quant-core 调用测试：动量、截面排名、等权分配、换手成本、walk-forward
分段都必须真的来自 quant_core，而不是偷偷保留了一份手写实现——
strategy.py 和 backtest.py 唯一负责的是"该不该持有"和"什么时候算什么
成本"这两个业务判断，不是重新实现这几个确定型公式（见
docs/architecture/strategy-project-conventions.md 第 7 节）。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd


class TestQuantCoreDelegation(unittest.TestCase):
    def test_momentum_scores_matches_quant_core_directly(self):
        from quant_core.indicators.trend import momentum as qc_momentum

        from strategy import _momentum_scores

        dates = pd.date_range("2026-01-01", periods=10, freq="D")
        closes = pd.DataFrame(
            {
                "trade_date": list(dates),
                "instrument_id": ["A"] * 10,
                "close": [10.0 * (1.01**i) for i in range(10)],
            }
        )
        scores = _momentum_scores(closes, lookback_sessions=5)
        close = pd.Series(closes["close"].to_numpy(), index=closes["trade_date"].to_numpy())
        expected = qc_momentum(close, window=5).iloc[-1] / close.iloc[-1 - 5]
        self.assertAlmostEqual(scores["A"], float(expected), places=10)

    def test_cross_sectional_rank_matches_quant_core_directly(self):
        from quant_core.factors.cross_section import cross_rank

        from strategy import _cross_sectional_rank

        scores = {"A": -0.05, "B": 0.10, "C": 0.02}
        got = _cross_sectional_rank(scores)
        expected = cross_rank(pd.DataFrame([scores])).iloc[0].dropna().to_dict()
        self.assertEqual(got, expected)

    def test_generate_targets_top_n_weights_match_quant_core_equal_weight(self):
        from datetime import date, datetime, time, timedelta, timezone

        from quant_core.portfolio import equal_weight

        from data import decision_calendar, prepare_data, sessions_between
        from strategy import generate_targets

        cst = timezone(timedelta(hours=8))
        sessions = sessions_between(date(2026, 1, 5), date(2026, 1, 30))
        rows = []
        # A/B/C 全部正动量、不同幅度，D 持平——top_n=2 应该精确选中动量
        # 最高的两个，权重精确是 quant_core.portfolio.equal_weight(2)。
        growth = {"A": 1.03, "B": 1.02, "C": 1.01, "D": 1.00}
        prices = dict.fromkeys(growth, 10.0)
        for session in sessions:
            for instrument_id, rate in growth.items():
                prices[instrument_id] = round(prices[instrument_id] * rate, 8) if session != sessions[0] else prices[instrument_id]
                rows.append(
                    {
                        "trade_date": session,
                        "instrument_id": instrument_id,
                        "known_at": datetime.combine(session, time(18, 0), tzinfo=cst),
                        "open": prices[instrument_id],
                        "high": prices[instrument_id],
                        "low": prices[instrument_id],
                        "close": prices[instrument_id],
                        "volume": 2_000_000.0,
                        "amount": prices[instrument_id] * 2_000_000.0,
                    }
                )
        raw = pd.DataFrame(rows)
        decisions = decision_calendar(sessions, every_sessions=10, decision_time=time(9, 0))
        prepared = prepare_data(raw, decisions=decisions)
        targets = generate_targets(
            prepared, decisions=decisions, lookback_sessions=5, absolute_trend_threshold=0.0, top_n=2
        )
        last_decision = decisions[-1]
        picked = targets[targets["decision_at"] == last_decision]
        self.assertEqual(set(picked["instrument_id"]), {"A", "B"})
        expected = float(equal_weight(2)[0])
        for weight in picked["target_weight"]:
            self.assertAlmostEqual(weight, expected, places=15)

    def test_turnover_cost_is_the_real_quant_core_function(self):
        from quant_core.execution.cost import turnover_cost

        import backtest

        self.assertIs(backtest.turnover_cost, turnover_cost)

    def test_walk_forward_split_is_the_real_quant_core_function(self):
        from quant_core.evaluation.splitting import walk_forward_split

        import run

        self.assertIs(run.walk_forward_split, walk_forward_split)


if __name__ == "__main__":
    unittest.main()
