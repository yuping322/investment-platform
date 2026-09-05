"""配置：所有会变的数值集中在这里（跨仓库约定 5）。

成本假设和制度参数不许散落在计算过程中。复制本骨架后，改这里即可，
不用去各个计算文件里翻。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class Costs:
    """成本假设。单边费率，卖出额外收印花税。

    滑点不是一个固定数字：换成 ADV（近 N 日平均成交额）分档 + Almgren-
    Chriss 冲击成本两部分，公式都来自 quant_core.execution.cost（见
    account/liquidity.py、execute.py::fee_for），账户仓库只负责这张表
    长什么样——这正是 quant-core 迁移清单里"公式归确定型、口径归语义型"
    的原则：分档表是这个市场/这批标的的流动性假设，不是数学事实，换一批
    标的、换一个市场，这张表就该跟着改。

    adv_tiers 沿用 short-alpha-admission 的五档表（quant-core 迁移清单
    B14 记录的历史基准）：ADV 分位 >=0.9 → 15bp，>=0.7 → 25bp，
    >=0.5 → 35bp，>=0.3 → 50bp，其余 80bp——分位越高（越流动）滑点越低。
    """

    commission: Decimal = Decimal("0.0003")
    stamp_tax_on_sell: Decimal = Decimal("0.0005")
    adv_tiers: tuple[tuple[float, float], ...] = (
        (0.9, 15.0),
        (0.7, 25.0),
        (0.5, 35.0),
        (0.3, 50.0),
    )
    adv_tier_default_bps: float = 80.0
    adv_window: int = 20
    vol_window: int = 20


@dataclass(frozen=True)
class Rules:
    """交易所制度参数。会随监管变化，所以是参数不是常量。

    new_listing_cooldown_sessions：新股距首次出现不足这个交易日数就不买
    （见 execute.py::is_buyable）。60 沿用 analysis_v2 的历史基准
    （quant-core 迁移清单 B9 记录）；具体标的距首次出现过了几个交易日
    由 quant_core.timeseries.pit.trading_days_since_first_seen 算，
    这里只定阈值。
    """

    lot_size: int = 100
    settlement_sessions: int = 1  # T+1
    cash_precision: Decimal = Decimal("0.01")
    new_listing_cooldown_sessions: int = 60


@dataclass(frozen=True)
class WalkForward:
    """purged walk-forward 分段参数，喂给
    quant_core.evaluation.splitting.walk_forward_split。

    这里没有需要调参的自由参数（signal.py 的动量窗口是写死的教科书示例），
    所以 train 区间在骨架里不做任何计算——分段纯粹是为了展示"回测报告
    应该按 OOS 窗口分段汇总，而不是一次跑完全程报一个数"这件事本身。
    真实仓库如果有参数寻优，寻优该发生在每折的 train 区间，出的参数只用
    于该折的 test 区间。
    """

    n_windows: int = 3
    min_train_sessions: int = 20
    min_test_sessions: int = 15
    expanding: bool = True


@dataclass(frozen=True)
class AccountConfig:
    account_id: str = "skeleton-demo"
    schema_version: str = "1.0.0"
    initial_cash: Decimal = Decimal("1000000.00")
    top_n: int = 3
    lookback_sessions: int = 20
    costs: Costs = field(default_factory=Costs)
    rules: Rules = field(default_factory=Rules)
    walk_forward: WalkForward = field(default_factory=WalkForward)


DEFAULT = AccountConfig()
