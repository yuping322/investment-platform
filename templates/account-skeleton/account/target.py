"""目标层：把信号变成目标权重。

只做"想持有什么"，不管"能不能买到"——那是 execute 层的事。两件事分开，
因为可成交性判定的口径会变，而目标构建的逻辑不该跟着变。
"""

from __future__ import annotations

from quant_core.portfolio import equal_weight


def top_n_equal_weight(
    scores: dict[str, float], *, top_n: int, min_score: float = 0.0
) -> dict[str, float]:
    """取分数最高的 N 个等权，且分数必须高于 min_score。

    并列时按标的代码排序，保证确定性。挑哪 N 个是本账户的业务判断；
    "N 个怎么等权"是纯数学，调用 quant_core.portfolio.equal_weight，
    不自己写 `1.0 / len(picked)`。

    min_score 的含义取决于调用方传入的分数口径：原始动量分数下，
    0.0 表示"至少要是正动量"；截面百分位排名下（quant_core.factors.
    cross_rank 的输出，落在 (0,1]），0.5 表示"至少要排在中位数以上"。
    target 层不解释分数的来源，只按调用方声明的阈值过滤——这是刻意的：
    只有调用方（daily.py）知道自己传进来的是原始分数还是排名。
    """
    if top_n <= 0 or not scores:
        return {}
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    picked = [symbol for symbol, score in ranked[:top_n] if score > min_score]
    if not picked:
        return {}
    weights = equal_weight(len(picked))
    return dict(zip(picked, weights.tolist(), strict=True))
