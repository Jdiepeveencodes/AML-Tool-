"""Exact training-augmentation counts. Suspicious rows are not confirmed fraud.

The verified builder materializes 1,750 distinct confirmed examples. An
experiment may keep a prefix of that pool. It does not copy an incident to
fill a larger request, and it does not delete baseline rows to lower prevalence.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from sentinel.exceptions import TrainingError
from sentinel.ml.augment import CONFIRMED_AUGMENTATION_COUNT


@dataclass(frozen=True)
class AugmentationPlan:
    """Additional confirmed-fraud rows and the prevalence that results."""

    mode: str
    existing_rows: int
    existing_fraud: int
    additional_fraud: int
    resulting_rows: int
    resulting_fraud: int
    existing_prevalence: float
    resulting_prevalence: float
    note: str


def plan_additional_records(
    existing_rows: int,
    existing_fraud: int,
    additional_fraud: int,
) -> AugmentationPlan:
    """Mode A: the user names how many extra confirmed-fraud rows to append."""
    _require_fold(existing_rows, existing_fraud)
    if type(additional_fraud) is not int or additional_fraud < 0:
        raise TrainingError("Additional fraud records must be a non-negative integer.")
    if additional_fraud > CONFIRMED_AUGMENTATION_COUNT:
        raise TrainingError(
            "The verified augmentation pool has "
            f"{CONFIRMED_AUGMENTATION_COUNT} distinct confirmed rows. "
            "Incidents were not copied to exceed that pool."
        )
    return _plan("additional", existing_rows, existing_fraud, additional_fraud)


def plan_target_prevalence(
    existing_rows: int,
    existing_fraud: int,
    target_percent: float,
) -> AugmentationPlan:
    """Mode B: solve for the extra confirmed rows that reach a target share.

    ``(fraud + added) / (rows + added) = target``. Rounding uses the smallest
    integer that meets the target. A target below the current share is rejected.
    """
    _require_fold(existing_rows, existing_fraud)
    if isinstance(target_percent, bool) or not isinstance(target_percent, (int, float)):
        raise TrainingError("Target prevalence must be a percentage.")
    target = float(target_percent) / 100.0
    if not math.isfinite(target) or target <= 0 or target >= 1:
        raise TrainingError("Target prevalence must be greater than 0% and less than 100%.")
    current = existing_fraud / existing_rows
    if target < current - 1e-12:
        raise TrainingError(
            "Target prevalence is below the existing training prevalence. "
            "Records were not removed and labels were not changed. "
            "A resampling strategy is not available."
        )
    if abs(target - current) <= 1e-12:
        return _plan("prevalence", existing_rows, existing_fraud, 0)
    exact = (target * existing_rows - existing_fraud) / (1.0 - target)
    additional = int(math.ceil(exact - 1e-9))
    if additional > CONFIRMED_AUGMENTATION_COUNT:
        raise TrainingError(
            f"Reaching {target_percent:g}% would require {additional} additional "
            f"confirmed rows. The verified pool has {CONFIRMED_AUGMENTATION_COUNT}. "
            "Incidents were not copied."
        )
    return _plan("prevalence", existing_rows, existing_fraud, additional)


def _require_fold(existing_rows: int, existing_fraud: int) -> None:
    if type(existing_rows) is not int or type(existing_fraud) is not int:
        raise TrainingError("Training fold counts must be integers.")
    if existing_rows <= 0 or existing_fraud < 0 or existing_fraud > existing_rows:
        raise TrainingError("Training fold counts are inconsistent.")


def _plan(mode: str, rows: int, fraud: int, additional: int) -> AugmentationPlan:
    resulting_rows = rows + additional
    resulting_fraud = fraud + additional
    return AugmentationPlan(
        mode=mode,
        existing_rows=rows,
        existing_fraud=fraud,
        additional_fraud=additional,
        resulting_rows=resulting_rows,
        resulting_fraud=resulting_fraud,
        existing_prevalence=round(fraud / rows, 6),
        resulting_prevalence=round(resulting_fraud / resulting_rows, 6),
        note=(
            "Additional rows are confirmed fraud from the verified training-only pool. "
            "Unresolved suspicious activity is not included. "
            "Evaluation rows are not appended."
        ),
    )
