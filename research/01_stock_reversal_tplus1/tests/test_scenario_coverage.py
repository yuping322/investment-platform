"""整段回测必须真的走过每一种组合场景。

这条测试存在的理由：`data.py` 的场景脚本按**会话序号**定位，而策略在哪几天
持仓由信号决定。改一个策略参数、改一个价格假设，都可能让"除权日"落进一段
空仓期——那一轮回测看起来一切正常，实际上什么也没检验。开发这份研究时
这种情况发生过四次。

所以覆盖本身是被断言的：每种摩擦、每种公司行动都必须在整段样本里至少
命中一次持仓。任何一条掉到 0，说明场景脚本要按
`docs/../README.md`"组合场景覆盖"一节重新对齐，不是把断言删掉。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import yaml

from backtest import run_ledger
from data import generate_synthetic_raw_bars, prepare_data
from strategy import generate_targets, target_panel

CONFIG_PATH = Path(__file__).resolve().parents[1] / "config.yaml"


class TestScenarioCoverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
        prepared = prepare_data(generate_synthetic_raw_bars(config), config)
        weights = target_panel(
            generate_targets(prepared, parameters=config["strategy"]).targets, prepared.sessions
        )
        cls.config = config
        cls.prepared = prepared
        cls.result = run_ledger(prepared, weights, config)

    def names_in(self, column: str) -> set[str]:
        hit = self.result.audit[self.result.audit[column] != ""]
        return {name for value in hit[column] for name in value.split(",")}

    def test_a_buy_was_blocked_by_a_sealed_limit_up(self):
        self.assertIn("688111.SH", self.names_in("blocked_buy"))

    def test_a_sell_was_blocked_by_a_sealed_limit_down(self):
        self.assertIn("000001.SZ", self.names_in("blocked_sell"))

    def test_suspension_blocked_both_a_buy_and_a_sell(self):
        self.assertIn("002415.SZ", self.names_in("blocked_buy"))
        self.assertIn("002415.SZ", self.names_in("blocked_sell"))

    def test_t_plus_one_bit_at_least_once(self):
        self.assertGreater(len(self.names_in("unsettled_sell")), 0)

    def test_a_cash_dividend_was_received_and_taxed(self):
        self.assertGreater(self.result.daily["dividend_tax"].sum(), 0.0)

    def test_a_split_hit_a_held_position(self):
        """除权日当天必须真的有仓位在手，否则 `apply_split` 作用在空仓上。"""
        from data import SCENARIOS

        split_session = self.prepared.sessions[SCENARIOS["300750.SZ"].split_at]
        row = self.result.audit[self.result.audit["trade_date"] == split_session]
        self.assertEqual(len(row), 1)
        self.assertGreater(row["n_positions"].iloc[0], 0)

    def test_a_delisting_liquidated_a_position_that_could_not_be_sold(self):
        """退市了结那天权益必须真的跳水——按 35% 回收率了结一笔卡住的仓位。"""
        from data import SCENARIOS

        delist_index = SCENARIOS["600007.SH"].delist_at
        liquidation_session = self.prepared.sessions[delist_index - 1]
        daily = self.result.daily.set_index("trade_date")
        position_index = list(daily.index).index(liquidation_session)
        before = daily["equity"].iloc[position_index - 1]
        after = daily["equity"].iloc[position_index]

        self.assertIn("600007.SH", self.names_in("blocked_sell"))
        self.assertLess(after / before - 1.0, -0.01)

    def test_every_cost_component_is_non_zero(self):
        """佣金、过户费、印花税、滑点、红利税：五项都要真的发生过。"""
        for component in ("commission", "transfer_fee", "stamp_duty", "slippage",
                          "dividend_tax"):
            self.assertGreater(
                self.result.daily[component].sum(), 0.0, f"{component} 从未发生"
            )

    def test_cash_is_a_real_position_not_a_rounding_remainder(self):
        """现金仓位是策略的一部分：平均仓位必须明显低于满仓。"""
        self.assertLess(self.result.audit["invested_fraction"].mean(), 0.9)
        self.assertGreater(self.result.audit["invested_fraction"].max(), 0.0)
        self.assertTrue((self.result.audit["cash"] >= 0.0).all())


if __name__ == "__main__":
    unittest.main()
