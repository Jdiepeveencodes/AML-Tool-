"""Evidence points for queue priority.

The weights are a fixed simulation policy. They are not fit on labels, and the
resulting points are not a probability of confirmed fraud.
"""

from __future__ import annotations

from collections.abc import Mapping

from sentinel.data.constants import (
    BALANCE_REASON_MIN_BASIS_POINTS,
    FREQUENCY_REASON_MIN_COUNT,
    REASON_AMOUNT_DEVIATION,
    REASON_AMOUNT_TO_BALANCE,
    REASON_GEOGRAPHY,
    REASON_PROFILE_CHANGE,
    REASON_UNFAMILIAR_COUNTERPARTY,
    REASON_UNFAMILIAR_DEVICE,
    REASON_UNUSUAL_FREQUENCY,
)

REASON_POINTS: dict[str, int] = {
    REASON_UNFAMILIAR_DEVICE: 20,
    REASON_GEOGRAPHY: 15,
    REASON_UNFAMILIAR_COUNTERPARTY: 15,
    REASON_PROFILE_CHANGE: 15,
    REASON_AMOUNT_DEVIATION: 15,
    REASON_UNUSUAL_FREQUENCY: 10,
    REASON_AMOUNT_TO_BALANCE: 10,
}


def observable_reasons(features: Mapping[str, object]) -> tuple[str, ...]:
    """Return the evidence codes that are true on one feature row."""
    found: list[str] = []
    if _flag(features, "unfamiliar_device"):
        found.append(REASON_UNFAMILIAR_DEVICE)
    if _flag(features, "geographic_inconsistency"):
        found.append(REASON_GEOGRAPHY)
    if _flag(features, "new_counterparty"):
        found.append(REASON_UNFAMILIAR_COUNTERPARTY)
    if _flag(features, "recent_profile_change"):
        found.append(REASON_PROFILE_CHANGE)
    if _flag(features, "amount_deviation"):
        found.append(REASON_AMOUNT_DEVIATION)
    if _number(features, "count_prior_1d") >= FREQUENCY_REASON_MIN_COUNT:
        found.append(REASON_UNUSUAL_FREQUENCY)
    if _number(features, "amount_to_balance_bp") >= BALANCE_REASON_MIN_BASIS_POINTS:
        found.append(REASON_AMOUNT_TO_BALANCE)
    return tuple(found)


def operational_risk_points(features: Mapping[str, object]) -> int:
    """Return integer evidence points from 0 to 100."""
    total = sum(REASON_POINTS[code] for code in observable_reasons(features))
    return min(total, 100)


def priority_band(points: int) -> str:
    """Map evidence points to a queue priority label."""
    if points >= 60:
        return "high"
    if points >= 30:
        return "medium"
    return "low"


def _flag(features: Mapping[str, object], name: str) -> bool:
    return _number(features, name) == 1


def _number(features: Mapping[str, object], name: str) -> int:
    return int(features[name])
