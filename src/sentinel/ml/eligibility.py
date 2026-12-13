"""Which datasets may be used for training, selection, and final evaluation."""

from __future__ import annotations

from sentinel.exceptions import TrainingError

TRAINING_DATASET_PURPOSES = frozenset({"BASELINE"})
AUGMENTATION_PURPOSE = "TRAINING_AUGMENTATION"
SELECTION_PURPOSES = frozenset({"VALIDATION"})
FINAL_EVALUATION_PURPOSES = frozenset({"LOCKED_TEST", "INDEPENDENT_HOLDOUT"})
ROBUSTNESS_PURPOSES = frozenset({"STRESS_TEST", "DRIFT_TEST"})
BLOCKED_TRAINING_PURPOSES = frozenset(
    {
        "LOCKED_TEST",
        "INDEPENDENT_HOLDOUT",
        "STRESS_TEST",
        "DRIFT_TEST",
        "VALIDATION",
        "DEMONSTRATION",
        "TRAINING_AUGMENTATION",
    }
)


def assert_training_dataset(purpose: str) -> None:
    """Allow only a baseline book. Its train fold is the training source."""
    if purpose in BLOCKED_TRAINING_PURPOSES:
        raise TrainingError(
            f"A {purpose} dataset cannot be used for training, preprocessing, "
            "feature selection, resampling, threshold tuning, or hyperparameter search."
        )
    if purpose not in TRAINING_DATASET_PURPOSES:
        raise TrainingError(f"Training requires a BASELINE dataset. Received {purpose}.")


def assert_robustness_dataset(purpose: str) -> None:
    """Stress and drift books are scored with a frozen model and are not fit."""
    if purpose not in ROBUSTNESS_PURPOSES:
        raise TrainingError(
            "Robustness scoring requires a STRESS_TEST or DRIFT_TEST dataset."
        )
