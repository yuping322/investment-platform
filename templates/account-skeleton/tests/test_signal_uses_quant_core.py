"""quant-core 调用测试：signal.py 的输出必须真的来自 quant_core，而不是
偷偷保留了一份手写实现。"""

from __future__ import annotations

import sys
import unittest
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from account.data import CST, generate_bars, sessions_between, close_panel, visible_bars  # noqa: E402
from account.signal import cross_sectional_rank_scores, momentum_scores  # noqa: E402
from account.target import top_n_equal_weight  # noqa: E402

SESSIONS = sessions_between(date(2026, 1, 1), date(2026, 6, 30))
BARS = generate_bars(["A", "B", "C", "D", "E"], SESSIONS)


class TestSignalUsesQuantCore(unittest.TestCase):
    def test_momentum_scores_matches_quant_core_directly(self):
        import pandas as pd
        from quant_core.indicators.trend import momentum as qc_momentum

        decision_at = datetime.combine(SESSIONS[40], datetime.min.time(), tzinfo=CST)
        visible = visible_bars(BARS, decision_at)
        panel = close_panel(visible)
        scores = momentum_scores(panel, lookback_sessions=20)

        # Recompute independently via quant_core for one symbol and check
        # the two agree exactly -- this is a "not a fork" check, not a
        # correctness check (correctness is quant_core's own test suite).
        symbol = next(iter(scores))
        dates, values = zip(*panel[symbol], strict=True)
        close = pd.Series(values, index=list(dates))
        expected = qc_momentum(close, window=20).iloc[-1] / close.iloc[-1 - 20]
        self.assertAlmostEqual(scores[symbol], float(expected), places=10)

    def test_cross_sectional_rank_scores_bounded_0_1(self):
        scores = {"A": -0.05, "B": 0.10, "C": 0.02, "D": -0.01, "E": 0.20}
        ranked = cross_sectional_rank_scores(scores)
        self.assertEqual(set(ranked), set(scores))
        for v in ranked.values():
            self.assertGreater(v, 0.0)
            self.assertLessEqual(v, 1.0)

    def test_cross_sectional_rank_scores_orders_symbols_correctly(self):
        scores = {"A": -0.05, "B": 0.10, "C": 0.02}
        ranked = cross_sectional_rank_scores(scores)
        self.assertLess(ranked["A"], ranked["C"])
        self.assertLess(ranked["C"], ranked["B"])

    def test_target_selection_uses_rank_and_median_filter(self):
        # Five names, ranks land at 0.2/0.4/0.6/0.8/1.0. min_score=0.5
        # should keep only the top three.
        scores = {"A": 1.0, "B": 2.0, "C": 3.0, "D": 4.0, "E": 5.0}
        ranked = cross_sectional_rank_scores(scores)
        targets = top_n_equal_weight(ranked, top_n=10, min_score=0.5)
        self.assertEqual(set(targets), {"C", "D", "E"})


if __name__ == "__main__":
    unittest.main()
