"""Deterministic integer allocation that sums to an exact total."""

from __future__ import annotations

import math

from sentinel.exceptions import GenerationError


def distribute_exact(total: int, weights: list[float]) -> list[int]:
    """Split ``total`` by ``weights`` using the largest-remainder method.

    The returned integers are non-negative and sum to ``total``.
    """
    if total < 0:
        raise GenerationError("Cannot distribute a negative total.")
    if not weights or any(weight < 0 for weight in weights):
        raise GenerationError("Allocation weights must be a non-empty non-negative list.")
    weight_sum = float(sum(weights))
    if weight_sum <= 0:
        raise GenerationError("Allocation weights must sum to a positive number.")
    raw = [total * weight / weight_sum for weight in weights]
    floors = [int(math.floor(value)) for value in raw]
    remainder = total - sum(floors)
    fractional_order = sorted(
        range(len(weights)),
        key=lambda index: (raw[index] - floors[index], -index),
        reverse=True,
    )
    for index in fractional_order[:remainder]:
        floors[index] += 1
    if sum(floors) != total:
        raise GenerationError("Largest-remainder allocation did not sum to the requested total.")
    return floors


def distribute_with_minimum(total: int, weights: list[float], minimum: int) -> list[int]:
    """Distribute ``total`` so every bucket receives at least ``minimum``."""
    count = len(weights)
    if minimum < 0:
        raise GenerationError("Allocation minimum cannot be negative.")
    if total < count * minimum:
        raise GenerationError(
            f"Need at least {count * minimum} items to give {minimum} to each of {count} buckets."
        )
    extra = distribute_exact(total - count * minimum, weights)
    return [value + minimum for value in extra]


def expand_categories(
    weights: dict[str, int],
    total: int,
    order: tuple[str, ...],
    *,
    at_least_one: bool,
) -> list[str]:
    """Expand a weight map into a stable list of category labels.

    When ``at_least_one`` is set and ``total`` can cover every category, each
    category appears at least once. A total of zero returns an empty list.
    """
    unknown = [key for key in weights if key not in order]
    if unknown or len(weights) != len(order):
        raise GenerationError("Category weights do not match the required order.")
    if total == 0:
        return []
    if total < 0:
        raise GenerationError("Category total cannot be negative.")
    if at_least_one and total >= len(order):
        base = dict.fromkeys(order, 1)
        extra_total = total - len(order)
        extra = distribute_exact(extra_total, [float(weights[key]) for key in order])
        counts = {key: base[key] + extra[index] for index, key in enumerate(order)}
    elif at_least_one:
        counts = dict.fromkeys(order, 0)
        for key in order[:total]:
            counts[key] = 1
    else:
        allocated = distribute_exact(total, [float(weights[key]) for key in order])
        counts = {key: allocated[index] for index, key in enumerate(order)}
    expanded: list[str] = []
    for key in order:
        expanded.extend([key] * counts[key])
    if len(expanded) != total:
        raise GenerationError("Category expansion did not produce the requested number of rows.")
    return expanded
