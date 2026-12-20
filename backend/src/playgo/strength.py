"""快速练习按主模型分别调整策略概率。人类棋风使用独立的 Human SL 策略。"""

import math
import random

from playgo import settings

# 各列依次为 15K、10K、5K、1K、1D、3D。以 19 路 Human SL 的同局面概率为参照。
# 指数越小，分布越平缓。TF3 低级位另用换色对弈检查，避免战斗时连续锁定一选。
_EXPONENTS = {
    settings.TRANSFORMER_MODEL_NAME: (0.55, 0.60, 0.66, 0.71, 0.73, 0.76),
    settings.STRONG_MODEL_NAME: (0.64, 0.65, 0.69, 0.75, 0.77, 0.82),
    settings.LITE_MODEL_NAME: (0.76, 0.77, 0.84, 0.94, 0.98, 1.06),
}


def quick_weights(
    policy: list[float], legal: set[int], rank: str, *, model: str
) -> dict[int, float]:
    """停一手为首选时返回空表。其余合法点全量参加抽样，不按前两名概率强制落子。"""
    # 原有离线轻量网沿用 CPU 系数。
    exponents = _EXPONENTS.get(model, _EXPONENTS[settings.LITE_MODEL_NAME])
    exponent = exponents[settings.QUICK_RANKS.index(rank)]
    weights = {
        point: w
        for point, w in enumerate(policy[:-1])
        if point in legal and math.isfinite(w) and w > 0
    }
    if not weights or policy[-1] >= max(weights.values()):
        return {}
    return {point: w**exponent for point, w in weights.items()}


def quick_move(policy: list[float], legal: set[int], rank: str, *, model: str) -> int | None:
    weights = quick_weights(policy, legal, rank, model=model)
    if not weights:
        return None
    # 围棋选点允许固定种子复测。
    return random.choices(list(weights), weights=list(weights.values()), k=1)[0]  # noqa: S311
