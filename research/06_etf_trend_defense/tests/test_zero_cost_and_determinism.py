"""覆盖 strategy-project-conventions.md 第 8 节测试优先级第 3、4 条：
零成本时净收益等于毛收益；相同输入与参数得到相同输出。
"""

from __future__ import annotations

import sys
import unittest
from datetime import date, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backtest import run_backtest
from data import decision_calendar, generate_synthetic_raw_bars, prepare_data, sessions_between
from strategy import generate_targets

UNIVERSE = [
    {"instrument_id": "A", "asset_class": "equity"},
    {"instrument_id": "B", "asset_class": "equity"},
    {"instrument_id": "C", "asset_class": "gold"},
]


def _run(*, seed: int = 1):
    sessions = sessions_between(date(2026, 1, 5), date(2026, 6, 30))
    raw = generate_synthetic_raw_bars(UNIVERSE, sessions, seed=seed)
    decisions = decision_calendar(sessions, every_sessions=5, decision_time=time(9, 0))
    prepared = prepare_data(raw, decisions=decisions)
    targets = generate_targets(
        prepared, decisions=decisions, lookback_sessions=10, absolute_trend_threshold=0.0, top_n=1
    )
    return sessions, decisions, prepared, targets


class TestZeroCostAndDeterminism(unittest.TestCase):
    def test_zero_cost_config_makes_net_return_equal_gross_return(self):
        sessions, decisions, prepared, targets = _run()
        result = run_backtest(
            targets,
            prepared,
            sessions,
            decisions=decisions,
            initial_aum=1_000_000.0,
            commission_bps=0.0,
            stamp_duty_bps=0.0,
            # adv_window 大到没有任何标的能凑够窗口，adv 恒为空——
            # turnover_cost 在 adv 缺失时跳过冲击成本项（见 quant_core.
            # execution.cost.turnover_cost 的说明），固定费用又是 0，
            # 两项加起来严格为 0，不是"足够小"。
            adv_window=10_000,
            vol_window=10,
        )
        self.assertTrue((result.daily["cost"] == 0.0).all())
        pd_testing_equal = (result.daily["gross_return"] - result.daily["net_return"]).abs() < 1e-15
        self.assertTrue(pd_testing_equal.all())

    def test_same_inputs_and_parameters_produce_identical_output(self):
        sessions_a, decisions_a, prepared_a, targets_a = _run(seed=7)
        sessions_b, decisions_b, prepared_b, targets_b = _run(seed=7)
        self.assertTrue(targets_a.equals(targets_b))

        result_a = run_backtest(
            targets_a, prepared_a, sessions_a, decisions=decisions_a,
            initial_aum=1_000_000.0, commission_bps=3.0, stamp_duty_bps=0.0,
            adv_window=20, vol_window=20,
        )
        result_b = run_backtest(
            targets_b, prepared_b, sessions_b, decisions=decisions_b,
            initial_aum=1_000_000.0, commission_bps=3.0, stamp_duty_bps=0.0,
            adv_window=20, vol_window=20,
        )
        self.assertTrue(result_a.daily.equals(result_b.daily))


if __name__ == "__main__":
    unittest.main()
