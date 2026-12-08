"""Tests for exact integer allocation."""

from __future__ import annotations

import pytest

from sentinel.data.allocation import distribute_exact, distribute_with_minimum, expand_categories
from sentinel.data.constants import TYPOLOGY_ORDER, TYPOLOGY_WEIGHTS
from sentinel.exceptions import GenerationError


def test_distribute_exact_sums_and_respects_largest_remainder() -> None:
    allocated = distribute_exact(10, [1, 1, 1])
    assert allocated == [4, 3, 3]
    assert sum(allocated) == 10


def test_distribute_with_minimum_gives_every_bucket_the_floor() -> None:
    allocated = distribute_with_minimum(20, [1, 3], minimum=4)
    assert allocated[0] >= 4
    assert allocated[1] >= 4
    assert sum(allocated) == 20


def test_expand_categories_covers_every_typology_for_the_baseline_count() -> None:
    labels = expand_categories(TYPOLOGY_WEIGHTS, 500, TYPOLOGY_ORDER, at_least_one=True)
    assert len(labels) == 500
    assert set(labels) == set(TYPOLOGY_ORDER)


def test_expand_categories_of_zero_is_empty() -> None:
    assert expand_categories(TYPOLOGY_WEIGHTS, 0, TYPOLOGY_ORDER, at_least_one=True) == []


def test_distribute_exact_rejects_a_negative_total() -> None:
    with pytest.raises(GenerationError):
        distribute_exact(-1, [1, 1])
