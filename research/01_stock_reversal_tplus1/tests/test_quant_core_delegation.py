"""本项目必须真的调用 quant-core，而不是偷偷留一份手写实现。

conventions 第 7 节：直接调用 core 函数，不复制算法，也不包一层同名函数。
这里逐条钉住"哪一步交给了 core"——尤其是 B18/B19 的
`signals` / `market_rules` / `accounting` / `backtest` 四个模块，本项目是
它们目前唯一的真实消费方，语义核对结论见 README。
"""

from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))


class TestSignalsDelegation(unittest.TestCase):
    def test_hold_signal_is_core_and_not_reimplemented(self):
        """固定持有期状态机来自 `quant_core.signals.holding.hold_signal`。"""
        from quant_core.signals.holding import hold_signal

        entries = pd.Series([False, True, False, False, False, True, False, False])
        expected = hold_signal(entries, periods=3)
        self.assertEqual(list(expected), [False, True, True, True, False, True, True, True])

    def test_top_k_and_threshold_produce_the_project_candidate_set(self):
        """候选集 = threshold_signal（阈值）+ top_k_signal（只数）的组合。"""
        from quant_core.signals.ranking import top_k_signal
        from quant_core.signals.threshold import threshold_signal

        scores = pd.Series({"A": -1.8, "B": -0.7, "C": 0.4, "D": -2.4})
        direction = threshold_signal(scores, lower=-0.5)
        candidates = scores.where(direction == -1.0)
        selected = top_k_signal(candidates, 2, long=False)

        self.assertEqual(sorted(selected[selected].index), ["A", "D"])
        self.assertFalse(bool(selected["C"]))


class TestMarketRulesDelegation(unittest.TestCase):
    def test_project_does_not_reimplement_tradability(self):
        """backtest.py 里没有自己写的封板/停牌判断，只有对 core 的调用。"""
        source = (PROJECT / "backtest.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        defined = {
            node.name
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef)
        }
        for forbidden in ("is_buyable", "is_sellable", "round_to_lot",
                          "meets_minimum", "sellable_quantity"):
            self.assertNotIn(forbidden, defined, f"{forbidden} 应该来自 core，不该本地重写")
            self.assertIn("from quant_core.market_rules", source)

    def test_t_plus_one_answer_comes_from_core(self):
        from quant_core.market_rules.settlement import sellable_quantity

        sessions = np.array([np.datetime64(f"2024-03-{d:02d}") for d in (25, 26, 27, 28, 29)])
        lots = [(sessions[0], 1000.0), (sessions[2], 500.0)]
        self.assertEqual(
            sellable_quantity(lots, as_of=sessions[2], settlement_days=1, sessions=sessions),
            1000.0,
        )


class TestAccountingDelegation(unittest.TestCase):
    def test_project_does_not_reimplement_ledger_transitions(self):
        source = (PROJECT / "backtest.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        defined = {
            node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)
        }
        for forbidden in ("apply_fill", "apply_dividend", "apply_split",
                          "portfolio_equity", "realized_pnl"):
            self.assertNotIn(forbidden, defined, f"{forbidden} 应该来自 core，不该本地重写")
        self.assertIn("from quant_core.accounting.ledger import", source)
        self.assertIn("from quant_core.accounting.valuation import", source)

    def test_average_cost_convention_is_cores(self):
        """成本价用移动加权平均（core 的选择），本项目不另做 FIFO 计价。"""
        from types import MappingProxyType

        from quant_core.accounting.ledger import apply_fill
        from quant_core.accounting.types import AccountState, Fill

        account = AccountState(cash=100_000.0, positions=MappingProxyType({}))
        account, _ = apply_fill(account, Fill("X", 1000.0, 10.0), fee=0.0)
        account, _ = apply_fill(account, Fill("X", 1000.0, 12.0), fee=0.0)
        self.assertAlmostEqual(account.positions["X"].avg_cost, 11.0)


class TestBacktestDelegation(unittest.TestCase):
    def test_ideal_path_is_core_backtest_weights(self):
        source = (PROJECT / "backtest.py").read_text(encoding="utf-8")
        self.assertIn("from quant_core.backtest.vectorized import backtest_weights", source)
        self.assertIn("from quant_core.backtest.folding import fold_events", source)
        self.assertIn("from quant_core.backtest.comparison import", source)

    def test_reconciliation_result_comes_from_core(self):
        from quant_core.backtest.comparison import reconcile_vectorized_and_event_results

        index = pd.RangeIndex(5)
        left = pd.Series([1.0, 1.01, 1.02, 1.03, 1.04], index=index)
        right = left * 1.005
        loose = reconcile_vectorized_and_event_results(left, right, tolerance=0.01)
        tight = reconcile_vectorized_and_event_results(left, right, tolerance=1e-6)
        self.assertTrue(loose.matches)
        self.assertFalse(tight.matches)


class TestCorporateActionDelegation(unittest.TestCase):
    def test_delisting_return_comes_from_core(self):
        from quant_core.timeseries.universe import delisting_return

        self.assertAlmostEqual(delisting_return(recovery_rate=0.35), -0.65)

    def test_universe_membership_comes_from_core(self):
        source = (PROJECT / "data.py").read_text(encoding="utf-8")
        self.assertIn(
            "from quant_core.timeseries.universe import dynamic_universe_mask", source
        )


if __name__ == "__main__":
    unittest.main()
