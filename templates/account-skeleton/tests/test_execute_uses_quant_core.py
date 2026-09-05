"""quant-core 调用测试：execute.py 的成本模型、run_backtest.py 的折切分
必须真的来自 quant_core，而不是偷偷保留了一份手写实现。"""

from __future__ import annotations

import itertools
import sys
import unittest
from datetime import UTC, date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

from account.config import DEFAULT
from account.data import sessions_between
from account.execute import fee_for, is_buyable
from account.liquidity import compute_latest_tenure, compute_liquidity_inputs
from account.target import top_n_equal_weight


class TestExecuteUsesQuantCore(unittest.TestCase):
    def test_fee_for_slippage_matches_tiered_slippage_directly(self):
        from quant_core.execution.cost import tiered_slippage

        costs = DEFAULT.costs
        for percentile in (0.95, 0.75, 0.55, 0.35, 0.05):
            gross = Decimal(100000)
            fee = fee_for(
                gross, "buy", costs, adv_percentile=percentile, adv_absolute=None, daily_volatility=None
            )
            expected_bps = float(
                tiered_slippage(
                    np.array([percentile]), tiers=costs.adv_tiers, default_bps=costs.adv_tier_default_bps
                )[0]
            )
            expected_rate = costs.commission + Decimal(str(expected_bps)) / Decimal(10000)
            self.assertEqual(fee, gross * expected_rate)

    def test_fee_for_missing_percentile_falls_back_to_default_tier(self):
        from quant_core.execution.cost import tiered_slippage

        costs = DEFAULT.costs
        gross = Decimal(100000)
        fee = fee_for(gross, "buy", costs, adv_percentile=None, adv_absolute=None, daily_volatility=None)
        default_bps = float(
            tiered_slippage(np.array([0.0]), tiers=costs.adv_tiers, default_bps=costs.adv_tier_default_bps)[0]
        )
        self.assertEqual(default_bps, costs.adv_tier_default_bps)
        expected_rate = costs.commission + Decimal(str(default_bps)) / Decimal(10000)
        self.assertEqual(fee, gross * expected_rate)

    def test_fee_for_includes_almgren_chriss_impact_matching_quant_core(self):
        from quant_core.execution.cost import almgren_chriss_impact

        costs = DEFAULT.costs
        gross = Decimal(500000)
        adv_absolute = 2_000_000.0
        daily_volatility = 0.02
        fee = fee_for(
            gross,
            "buy",
            costs,
            adv_percentile=0.5,
            adv_absolute=adv_absolute,
            daily_volatility=daily_volatility,
        )
        without_impact = fee_for(
            gross, "buy", costs, adv_percentile=0.5, adv_absolute=None, daily_volatility=None
        )
        expected_impact_bps = almgren_chriss_impact(
            trade_value=float(gross), adv_20d=adv_absolute, daily_volatility=daily_volatility
        )
        expected_impact = gross * (Decimal(str(expected_impact_bps)) / Decimal(10000))
        self.assertEqual(fee - without_impact, expected_impact)

    def test_fee_higher_for_less_liquid_symbol(self):
        """流动性差（ADV 分位低）的标的滑点必须更高，费率方向不能反。"""
        costs = DEFAULT.costs
        gross = Decimal(100000)
        liquid_fee = fee_for(gross, "buy", costs, adv_percentile=0.95, adv_absolute=None, daily_volatility=None)
        illiquid_fee = fee_for(gross, "buy", costs, adv_percentile=0.1, adv_absolute=None, daily_volatility=None)
        self.assertGreater(illiquid_fee, liquid_fee)

    def test_compute_liquidity_inputs_percentile_matches_cross_rank_directly(self):
        import pandas as pd
        from quant_core.factors.cross_section import cross_rank

        universe = ["A", "B", "C", "D", "E"]
        d0 = date(2026, 1, 2)
        amounts = {sym: [(d0, float(i + 1) * 1000.0)] for i, sym in enumerate(universe)}
        closes = {sym: [(d0, 10.0)] for sym in universe}
        # adv_window=1 so a single observation already qualifies.
        _adv_abs, adv_pct, _vol = compute_liquidity_inputs(
            closes, amounts, universe, adv_window=1, vol_window=1
        )
        raw = {sym: amounts[sym][0][1] for sym in universe}
        expected = cross_rank(pd.DataFrame([raw])).iloc[0].dropna().to_dict()
        self.assertEqual(adv_pct, expected)

    def test_compute_latest_tenure_matches_quant_core_directly(self):
        import pandas as pd
        from quant_core.timeseries.pit import trading_days_since_first_seen

        bars_long = [
            (date(2026, 1, 2), "A"),
            (date(2026, 1, 2), "B"),
            (date(2026, 1, 5), "A"),
            (date(2026, 1, 5), "B"),
            (date(2026, 1, 6), "A"),
        ]
        got = compute_latest_tenure(bars_long)

        dates = pd.Series([d for d, _ in bars_long])
        symbols = pd.Series([s for _, s in bars_long])
        tenure = trading_days_since_first_seen(dates, symbols)
        frame = pd.DataFrame({"date": dates, "symbol": symbols, "tenure": tenure})
        expected = frame.loc[frame.groupby("symbol")["date"].idxmax()].set_index("symbol")["tenure"].to_dict()

        self.assertEqual(got, expected)
        # A appears on all 3 dates (tenure 0,1,2 at unique dates 0,1,2); its
        # latest visible row is the 3rd unique date -> tenure 2.
        self.assertEqual(got["A"], 2)
        # B only appears on the first two unique dates -> latest tenure 1.
        self.assertEqual(got["B"], 1)

    def test_is_buyable_blocks_symbol_still_in_new_listing_cooldown(self):
        from datetime import datetime

        from account.data import Bar

        bar = Bar(
            symbol="X",
            trade_date=date(2026, 3, 1),
            close=10.0,
            volume=1_000_000.0,
            up_limit=11.0,
            down_limit=9.0,
            known_at=datetime(2026, 3, 1, tzinfo=UTC),
        )
        self.assertFalse(is_buyable(bar, tenure_sessions=10, cooldown_sessions=60))
        self.assertTrue(is_buyable(bar, tenure_sessions=60, cooldown_sessions=60))
        self.assertTrue(is_buyable(bar, tenure_sessions=None, cooldown_sessions=60))

    def test_top_n_equal_weight_matches_quant_core_equal_weight_directly(self):
        from quant_core.portfolio import equal_weight

        scores = {"A": 1.0, "B": 2.0, "C": 3.0, "D": 4.0, "E": 5.0}
        targets = top_n_equal_weight(scores, top_n=3, min_score=0.0)
        self.assertEqual(set(targets), {"C", "D", "E"})
        expected_weight = float(equal_weight(3)[0])
        for weight in targets.values():
            self.assertAlmostEqual(weight, expected_weight, places=15)

    def test_run_backtest_binds_walk_forward_split_from_quant_core(self):
        """身份检查（not just equal）：run_backtest.py 命名空间里的
        walk_forward_split 必须是 quant_core 那个函数对象本身，不是同名的
        本地重实现。"""
        from quant_core.evaluation.splitting import walk_forward_split

        import run_backtest

        self.assertIs(run_backtest.walk_forward_split, walk_forward_split)

    def test_walk_forward_folds_cover_a_non_overlapping_test_partition(self):
        from quant_core.evaluation.splitting import walk_forward_split

        sessions = sessions_between(date(2026, 1, 1), date(2026, 6, 30))
        wf = DEFAULT.walk_forward
        folds = walk_forward_split(
            len(sessions),
            min_train=wf.min_train_sessions,
            min_test=wf.min_test_sessions,
            n_windows=wf.n_windows,
            expanding=wf.expanding,
        )
        self.assertGreater(len(folds), 0)
        for fold in folds:
            self.assertLessEqual(fold.train_end, fold.test_start)
            self.assertLess(fold.test_start, fold.test_end)
        for a, b in itertools.pairwise(folds):
            self.assertLessEqual(a.test_end, b.test_start)


if __name__ == "__main__":
    unittest.main()
