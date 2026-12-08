"""Choose the supervised alert model from validation metrics only."""

from __future__ import annotations

from dataclasses import dataclass

from sentinel.exceptions import TrainingError

SUPERVISED_MODELS = ("logistic_regression", "random_forest")
STAGES = ("before_augmentation", "after_augmentation")
STAGE_DIR = {
    "before_augmentation": "before",
    "after_augmentation": "after",
}


@dataclass(frozen=True)
class AlertModelChoice:
    """The supervised model whose validation F1 won the comparison."""

    stage: str
    name: str
    threshold: float
    validation_f1: float
    validation_precision: float
    validation_alert_volume: int


def choose_alert_model(report: dict[str, object]) -> AlertModelChoice:
    """Pick the stratified model with the best validation operating point.

    Ties prefer higher precision, then fewer alerts, then the model fit before
    augmentation, then logistic regression. Test metrics are not read.
    """
    stratified = report.get("stratified")
    if not isinstance(stratified, dict):
        raise TrainingError("Metrics are missing the stratified comparison.")
    best: tuple[tuple[float, float, int, int, int], AlertModelChoice] | None = None
    for stage in STAGES:
        block = stratified.get(stage)
        if not isinstance(block, dict):
            raise TrainingError(f"Metrics are missing the {stage} stratified block.")
        for name in SUPERVISED_MODELS:
            choice = _candidate(block.get(name), stage, name)
            if choice is None:
                continue
            rank = (
                choice.validation_f1,
                choice.validation_precision,
                -choice.validation_alert_volume,
                1 if stage == "before_augmentation" else 0,
                1 if name == "logistic_regression" else 0,
            )
            if best is None or rank > best[0]:
                best = (rank, choice)
    if best is None:
        raise TrainingError("No fitted supervised model is available for the alert queue.")
    return best[1]


def _candidate(payload: object, stage: str, name: str) -> AlertModelChoice | None:
    if not isinstance(payload, dict) or payload.get("status") != "fit":
        return None
    validation = payload.get("validation")
    threshold = payload.get("threshold")
    if not isinstance(validation, dict) or not isinstance(threshold, int | float):
        raise TrainingError(f"{stage} {name} is missing a validation threshold.")
    return AlertModelChoice(
        stage=stage,
        name=name,
        threshold=float(threshold),
        validation_f1=float(validation["f1"]),
        validation_precision=float(validation["precision"]),
        validation_alert_volume=int(validation["alert_volume"]),
    )
