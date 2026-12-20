"""§3.1 ТЗ: битовая маска ответов и процент совместимости."""

import itertools
import random

import pytest

from conftest import load_module

q = load_module("questionnaire", "services/profile/app/services/questionnaire.py")


def mask(values):
    return q.to_bitmask(dict(zip(q.QUESTION_IDS, values)))


def percent(a, b):
    return q.compatibility_percent(mask(a), mask(b))










def test_identical_answers_give_100_percent():
    assert percent([3, 1, 4, 0, 2, 2, 4, 1, 3, 0], [3, 1, 4, 0, 2, 2, 4, 1, 3, 0]) == 100


def test_opposite_answers_give_0_percent():
    assert percent([4] * 10, [0] * 10) == 0




def test_compatibility_is_symmetric_and_matches_sum_of_differences():
    rng = random.Random(42)
    for _ in range(300):
        a = [rng.randint(0, 4) for _ in range(10)]
        b = [rng.randint(0, 4) for _ in range(10)]
        distance = sum(abs(x - y) for x, y in zip(a, b))
        expected = round((1 - distance / 40) * 100)
        assert percent(a, b) == percent(b, a) == expected
        assert 0 <= expected <= 100
