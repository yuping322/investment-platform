"""strategy-project-conventions.md 第 8 节要求的五类测试。

1. 增加未来数据不改变历史目标；
2. `effective_from` 不早于 `decision_at`，且符合本项目声明的成交延迟；
3. 零成本时净收益等于毛收益；
4. 相同输入与参数得到相同输出；
5. 一个小型手算样本得到预期目标和收益。
"""

from __future__ import annotations

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import yaml

from backtest import run_ledger, run_vectorized
from data import (
    generate_synthetic_raw_bars,
    prepare_data,
    sessions_between,
    visible_as_of,
)
from strategy import decision_calendar, generate_targets, target_panel

CONFIG_PATH = Path(__file__).resolve().parents[1] / "config.yaml"


def load_config() -> dict:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def pipeline(config: dict):
    prepared = prepare_data(generate_synthetic_raw_bars(config), config)
    targets = generate_targets(prepared, parameters=config["strategy"])
    return prepared, targets, target_panel(targets.targets, prepared.sessions)


class TestNoLookahead(unittest.TestCase):
    def test_extending_the_sample_does_not_change_earlier_targets(self):
        """把样本尾部延长一年，早期的目标权重必须逐行相同。

        这一条同时守住两件事：策略没有用未来数据，合成生成器也没有——
        场景脚本用固定的会话序号定位，而不是样本长度的分数。
        """
        short_config = load_config()
        long_config = load_config()
        long_config["sample"]["end_date"] = "2026-12-31"

        _, _, short_weights = pipeline(short_config)
        _, _, long_weights = pipeline(long_config)

        overlap = short_weights.index
        pd.testing.assert_frame_equal(
            short_weights, long_weights.loc[overlap], check_freq=False
        )

    def test_visible_as_of_never_returns_a_row_from_the_future(self):
        """`visible_as_of` 是本项目唯一的可见性判断，必须只给出已知的行。"""
        config = load_config()
        prepared, _, _ = pipeline(config)
        decision_at = decision_calendar(prepared.sessions)[100]
        visible = visible_as_of(prepared, decision_at)

        self.assertTrue((visible["known_at"] <= decision_at).all())
        self.assertEqual(visible["trade_date"].max(), prepared.sessions[100])


class TestExecutionTiming(unittest.TestCase):
    def test_effective_from_is_the_next_session_open(self):
        """成交时点 = 决策日的下一个**交易日** 09:30，不是下一个自然日。"""
        config = load_config()
        prepared, targets, _ = pipeline(config)
        frame = targets.targets

        self.assertTrue((frame["effective_from"] > frame["decision_at"]).all())

        index = {session: position for position, session in enumerate(prepared.sessions)}
        sample = frame.drop_duplicates("decision_at").head(200)
        for decision_at, effective_from in zip(
            sample["decision_at"], sample["effective_from"], strict=True
        ):
            expected = prepared.sessions[index[decision_at.date()] + 1]
            self.assertEqual(effective_from.date(), expected)
            self.assertEqual(effective_from.hour, 9)

    def test_the_calendar_really_skips_weekends_and_holidays(self):
        """月末落在周末、春节连休：T+1 必须跨过去，否则场景是假的。"""
        sessions = sessions_between(date(2024, 3, 25), date(2024, 4, 3))
        self.assertNotIn(date(2024, 3, 30), sessions)   # 周六，3 月末
        self.assertNotIn(date(2024, 3, 31), sessions)   # 周日
        self.assertEqual(sessions[sessions.index(date(2024, 3, 29)) + 1], date(2024, 4, 1))

        spring = sessions_between(date(2024, 2, 8), date(2024, 2, 20))
        self.assertEqual(spring[spring.index(date(2024, 2, 8)) + 1], date(2024, 2, 19))
        self.assertGreater(
            (date(2024, 2, 19) - date(2024, 2, 8)).days, timedelta(days=7).days
        )


class TestCostsAndDeterminism(unittest.TestCase):
    def test_zero_cost_makes_net_equal_gross(self):
        config = load_config()
        for rate in ("commission_bps", "commission_min", "stamp_duty_bps",
                     "transfer_fee_bps", "slippage_bps"):
            config["costs"][rate] = 0.0
        prepared, _, weights = pipeline(config)

        ideal = run_vectorized(prepared, weights, config)
        pd.testing.assert_series_equal(ideal.gross_returns, ideal.net_returns)

        ledger = run_ledger(prepared, weights, config)
        self.assertAlmostEqual(ledger.audit["trading_cost"].sum(), 0.0, places=9)
        self.assertAlmostEqual(ledger.audit["slippage"].sum(), 0.0, places=9)
        # 红利税**不**跟着执行成本一起归零：它是对收入征的税，不是成交的
        # 代价。把它算进 `cost` 但不算进 `trading_cost`，就是为了让这条
        # 区别在审计表上看得见。
        self.assertGreater(ledger.audit["dividend_tax"].sum(), 0.0)

    def test_costs_strictly_reduce_the_final_nav(self):
        """费用不是装饰：同一段行情，收费的净值必须低于不收费的。"""
        free = load_config()
        for rate in ("commission_bps", "commission_min", "stamp_duty_bps",
                     "transfer_fee_bps", "slippage_bps"):
            free["costs"][rate] = 0.0
        charged = load_config()

        prepared, _, weights = pipeline(charged)
        self.assertLess(
            run_ledger(prepared, weights, charged).daily["nav"].iloc[-1],
            run_ledger(prepared, weights, free).daily["nav"].iloc[-1],
        )

    def test_same_inputs_give_the_same_outputs(self):
        config = load_config()
        first_prepared, _, first_weights = pipeline(config)
        second_prepared, _, second_weights = pipeline(config)

        pd.testing.assert_frame_equal(first_weights, second_weights)
        pd.testing.assert_frame_equal(
            run_ledger(first_prepared, first_weights, config).daily,
            run_ledger(second_prepared, second_weights, config).daily,
        )


class TestHandComputedSample(unittest.TestCase):
    """一个手算得出的两日样本：一次买入、一次卖出，逐项对上。"""

    def test_buy_then_sell_matches_a_hand_computation(self):
        from _fixtures import CALENDAR, SESSIONS, book, config, event

        from backtest import make_transition

        settings = config(costs={"slippage_bps": 10.0})
        transition = make_transition(settings, CALENDAR)
        bar = {"open": 10.0, "close": 10.5, "up_limit": 11.0, "down_limit": 9.0,
               "volume": 1.0e7}

        # 第 1 天：100 万现金，目标 50%。
        #   成交价 = 10.00 x (1 + 0.001) = 10.01
        #   500000 / 10.01 = 49950.0499... -> 向下取整到手 = 49900 股
        #   名义 = 49900 x 10.01 = 499,499 元
        #   佣金 = max(499499 x 2.5bp, 5) = 124.87475；过户费 = 4.99499
        #   现金 = 1,000,000 - 499,499 - 129.86974 = 500,371.13026
        after_buy, buy = transition(book(1_000_000.0), event(
            SESSIONS[0], {"600000.SH": bar}, {"600000.SH": 0.5}
        ))
        self.assertEqual(after_buy.account.positions["600000.SH"].quantity, 49_900.0)
        self.assertAlmostEqual(after_buy.account.positions["600000.SH"].avg_cost, 10.01)
        self.assertAlmostEqual(buy["trading_cost"], 124.87475 + 4.99499, places=6)
        self.assertAlmostEqual(buy["slippage"], 49_900.0 * 10.0 * 0.001, places=6)
        self.assertAlmostEqual(after_buy.account.cash, 500_371.13026, places=5)
        #   收盘估值 = 现金 + 49900 x 10.5
        self.assertAlmostEqual(buy["equity"], 500_371.13026 + 523_950.0, places=5)

        # 第 2 天：清仓。前一天买的，T+1 已结算，可以全卖。
        #   成交价 = 10.00 x (1 - 0.001) = 9.99
        #   名义 = 49900 x 9.99 = 498,501 元
        #   佣金 124.62525 + 过户费 4.98501 + 印花税 249.2505 = 378.86076
        after_sell, sell = transition(after_buy, event(
            SESSIONS[1], {"600000.SH": bar}, {"600000.SH": 0.0}
        ))
        self.assertEqual(after_sell.account.positions, {})
        self.assertAlmostEqual(sell["trading_cost"], 124.62525 + 4.98501 + 249.2505, places=6)
        self.assertAlmostEqual(
            after_sell.account.cash, 500_371.13026 + 498_501.0 - 378.86076, places=5
        )
        # 一买一卖、价格没变，亏的正好是两次费用加上双边滑点。
        self.assertAlmostEqual(
            1_000_000.0 - after_sell.account.cash,
            129.86974 + 378.86076 + 49_900.0 * 0.02,
            places=5,
        )


if __name__ == "__main__":
    unittest.main()
