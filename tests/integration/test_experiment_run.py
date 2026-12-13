"""One logistic experiment on the test book, kept out of the published model."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.conftest import settings_for

from sentinel.data.generate import generate_book
from sentinel.exceptions import TrainingError
from sentinel.features.point_in_time import FORBIDDEN_FEATURE_COLUMNS, MODEL_INPUT_COLUMNS
from sentinel.ml.experiments import (
    ExperimentRequest,
    assert_artifact,
    execute_experiment,
    score_frozen,
)
from sentinel.ml.train import load_modeling_frames


def test_experiment_trains_once_and_leaves_the_published_model(
    project_root: Path,
    tmp_path: Path,
) -> None:
    settings = settings_for(project_root, tmp_path)
    generate_book(settings, write_csv=False)
    published = project_root / "reports" / "model" / "metrics.json"
    published_before = published.read_bytes() if published.is_file() else None
    request = ExperimentRequest(
        name="test-book logistic",
        dataset_id="test-book",
        dataset_purpose="BASELINE",
        dataset_fingerprint="test-book",
        generator_version="lab-1.0.0",
        partition="stratified",
        model="logistic_regression",
        seed=settings.seed,
        class_weight="none",
        n_estimators=30,
        mode="additional",
        additional_fraud=0,
        target_percent=0.0,
        authorize_final_test=True,
        influenced_by_prior_final_test=False,
    )
    output = tmp_path / "experiments"
    record = execute_experiment(
        request,
        settings.database_path,
        output,
        project_root,
        settings.simulation_end,
    )
    assert record["run_status"] == "COMPLETED"
    assert record["approval_status"] == "EXPERIMENTAL"
    assert [item["state"] for item in record["state_log"]] == [
        "CONFIGURED",
        "VALIDATED",
        "TRAINING",
        "EVALUATING",
        "COMPLETED",
    ]
    assert record["suspected_rows_excluded"] == 16
    assert record["augmentation"]["additional_fraud"] == 0
    fold_rows = (
        record["baseline_training_rows"] + record["validation_rows"] + record["test_rows"]
    )
    assert fold_rows == 484
    assert record["training_rows"] == record["baseline_training_rows"]
    assert set(record["feature_columns"]).isdisjoint(FORBIDDEN_FEATURE_COLUMNS)
    assert record["feature_columns"] == list(MODEL_INPUT_COLUMNS)
    assert record["amount_cents_scaler_mean"] is not None
    validation = record["validation"]
    matrix = validation["confusion_matrix"]
    assert sum(matrix.values()) == validation["rows"]
    assert matrix["true_positive"] + matrix["false_positive"] == validation["alert_volume"]
    assert validation["confirmed_fraud_value_cents"] + validation["missed_fraud_value_cents"] >= 0
    assert record["final_test"]["rows"] == record["test_rows"]
    assert record["final_test"]["prevalence"] == round(
        record["test_positives"] / record["test_rows"], 6
    )
    assert_artifact(output, record)
    artifact = output / str(record["model_artifact"])
    stamp = artifact.stat().st_mtime_ns
    repeated = execute_experiment(
        request,
        settings.database_path,
        output,
        project_root,
        settings.simulation_end,
    )
    assert repeated["validation"]["f1"] == validation["f1"]
    assert artifact.stat().st_mtime_ns == stamp
    frozen = score_frozen(
        record["experiment_id"],
        output,
        settings.database_path,
        dataset_id="stress-book",
        dataset_purpose="STRESS_TEST",
        dataset_fingerprint="stress-book",
        authorized=False,
    )
    assert frozen["refit"] is False
    assert frozen["threshold"] == record["threshold"]
    assert artifact.stat().st_mtime_ns == stamp
    with pytest.raises(TrainingError, match="explicit authorization"):
        score_frozen(
            record["experiment_id"],
            output,
            settings.database_path,
            dataset_id="locked-book",
            dataset_purpose="LOCKED_TEST",
            dataset_fingerprint="locked-book",
            authorized=False,
        )
    frames = load_modeling_frames(settings)
    assert "email" not in frames["customers"].columns
    assert "label_role" not in frames["transactions"].columns
    published_after = published.read_bytes() if published.is_file() else None
    assert published_before == published_after
