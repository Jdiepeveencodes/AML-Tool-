"""A small-profile training run keeps the test book free of augmentation."""

from __future__ import annotations

from pathlib import Path

from tests.conftest import settings_for

from sentinel.data.generate import generate_book
from sentinel.ml.train import run_training


def test_training_excludes_suspicion_and_locks_the_test_set(
    project_root: Path,
    tmp_path: Path,
) -> None:
    settings = settings_for(project_root, tmp_path)
    generate_book(settings, write_csv=False)
    report = run_training(
        settings,
        tmp_path / "model",
        n_estimators=10,
        save_models=False,
    )

    assert report["binary_rows"] == 484
    assert report["suspected_rows_excluded"] == 16
    assert report["augmentation"]["confirmed_added_to_training"] == 1_750
    assert report["augmentation"]["suspected_money_mule_excluded_from_training"] == 250
    stratified = report["stratified"]
    counts = stratified["counts"]
    assert counts["train"]["rows"] + counts["validation"]["rows"] + counts["test"]["rows"] == 484
    assert counts["test"]["rows"] == 97
    assert stratified["augmented_training_rows"] == counts["train"]["rows"] + 1_750
    assert stratified["test_rows_identical_before_and_after"] is True

    before = stratified["before_augmentation"]["logistic_regression"]
    after = stratified["after_augmentation"]["logistic_regression"]
    assert before["threshold_selected_on"] == "validation"
    assert after["threshold_selected_on"] == "validation"
    assert before["score_kind"] == "classifier_score"
    assert before["amount_cents_scaler_mean"] == before["amount_cents_training_mean"]
    assert before["test"]["rows"] == after["test"]["rows"]
    assert stratified["before_augmentation"]["majority_class"]["score_kind"] == "majority_score"
    assert stratified["before_augmentation"]["isolation_forest"]["score_kind"] == "anomaly_score"
    assert stratified["before_augmentation"]["majority_class"]["test"]["recall"] == 0.0
