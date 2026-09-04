"""目标层：把信号变成目标权重。

只做"想持有什么"，不管"能不能买到"——那是 execute 层的事。两件事分开，
因为可成交性判定的口径会变，而目标构建的逻辑不该跟着变。
"""

from __future__ import annotations


def top_n_equal_weight(scores: dict[str, float], *, top_n: int) -> dict[str, float]:
    """取分数最高的 N 个等权。并列时按标的代码排序，保证确定性。"""
    if top_n <= 0 or not scores:
        return {}
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    picked = [symbol for symbol, score in ranked[:top_n] if score > 0]
    if not picked:
        return {}
    weight = 1.0 / len(picked)
    return {symbol: weight for symbol in picked}
