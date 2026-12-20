"""快速练习的各模型档位、全策略采样与停一手。"""

from itertools import pairwise
from unittest.mock import Mock

import pytest

from playgo import settings, strength


@pytest.mark.parametrize(
    "model",
    [
        settings.TRANSFORMER_MODEL_NAME,
        settings.STRONG_MODEL_NAME,
        settings.LITE_MODEL_NAME,
        settings.LEGACY_LITE_MODEL_NAME,
    ],
)
@pytest.mark.parametrize("size", settings.BOARD_SIZES)
def test_rank_increases_preference_for_likely_moves(model, size):
    policy = [0.95, 0.03, 0.01] + [0.0] * (size**2 - 3) + [0.01]
    rates = []
    for key in settings.QUICK_RANKS:
        weights = strength.quick_weights(policy, {0, 1, 2}, key, model=model)
        rates.append(weights[0] / sum(weights.values()))
    assert all(a < b for a, b in pairwise(rates))
    assert 0.5 < rates[0] < rates[-1] < 1


def test_peaked_policy_does_not_force_top_or_promote_top_pair(monkeypatch):
    choose = Mock(return_value=[1])
    monkeypatch.setattr(strength.random, "choices", choose)
    model = settings.TRANSFORMER_MODEL_NAME
    policy = [0.95, 0.03, 0.01, 0.01]
    assert strength.quick_move(policy, {0, 1, 2}, "10k", model=model) == 1
    assert choose.call_args.args[0] == [0, 1, 2]
    assert choose.call_args.kwargs["weights"] == pytest.approx([w**0.60 for w in policy[:-1]])


def test_two_dominant_candidates_do_not_lock_low_ranks_to_the_first():
    # 大部分概率落在两手上。旧规则会在这里直接选第一手。
    policy = [0.74, 0.24] + [0.02 / 359] * 359 + [0.0]
    weights = strength.quick_weights(
        policy, set(range(361)), "10k", model=settings.TRANSFORMER_MODEL_NAME
    )
    assert len(weights) == 361
    assert weights[0] > weights[1] > 0
    assert weights[0] / sum(weights.values()) < 0.74


def test_calibration_by_weights_not_backend():
    def top(model):
        w = strength.quick_weights([0.8, 0.2, 0], {0, 1}, "10k", model=model)
        return w[0] / sum(w.values())

    assert top(settings.TRANSFORMER_MODEL_NAME) < top(settings.STRONG_MODEL_NAME)
    assert top(settings.STRONG_MODEL_NAME) < top(settings.LITE_MODEL_NAME)
    assert top(settings.LEGACY_LITE_MODEL_NAME) == top(settings.LITE_MODEL_NAME)


def test_rank_uses_full_legal_policy_not_search_candidates(monkeypatch):
    policy = [0.001] * 362
    policy[0], policy[10], policy[-1] = 0.15, 0.01, 0.0
    policy[1] = -1  # 引擎非法点
    sample = Mock(return_value=[10])
    monkeypatch.setattr(strength.random, "choices", sample)
    move = strength.quick_move(policy, set(range(1, 361)), "15k", model=settings.LITE_MODEL_NAME)
    assert move == 10
    assert sample.call_args.args[0] == list(range(2, 361))


@pytest.mark.parametrize("legal", [set(), {0, 1}])
def test_quick_pass_when_top_policy_is_pass_or_no_legal_moves(legal):
    assert strength.quick_move([0.1, 0.1, 0.8], legal, "15k", model="test") is None
