"""Eligibility, augmentation math, isolation, and registry rules."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest

from sentinel.exceptions import TrainingError
from sentinel.ml.augmentation_plan import plan_additional_records, plan_target_prevalence
from sentinel.ml.eligibility import assert_robustness_dataset, assert_training_dataset
from sentinel.ml.experiments import (
    ExperimentRegistry,
    ExperimentRequest,
    assert_experiment_directory,
    cancel_experiment,
    comparisons_are_compatible,
    execute_experiment,
    experiment_id,
)
from sentinel.ml.metrics import evaluate_scores
from sentinel.ml.splits import assert_isolated, customer_group_partition, stratified_partition
from sentinel.ml.workload import investigative_workload


def _request(**overrides: object) -> ExperimentRequest:
    payload: dict[str, object] = {
        "name": "unit",
        "dataset_id": "dataset",
        "dataset_purpose": "BASELINE",
        "dataset_fingerprint": "abc",
        "generator_version": "lab-1.0.0",
        "partition": "stratified",
        "model": "logistic_regression",
        "seed": 42,
        "class_weight": "none",
        "n_estimators": 30,
        "mode": "additional",
        "additional_fraud": 0,
        "target_percent": 0.0,
        "authorize_final_test": False,
        "influenced_by_prior_final_test": False,
    }
    payload.update(overrides)
    return ExperimentRequest(**payload)  # type: ignore[arg-type]


def test_only_a_baseline_book_can_train() -> None:
    assert_training_dataset("BASELINE")
    for purpose in (
        "LOCKED_TEST",
        "INDEPENDENT_HOLDOUT",
        "STRESS_TEST",
        "DRIFT_TEST",
        "VALIDATION",
        "DEMONSTRATION",
        "TRAINING_AUGMENTATION",
    ):
        with pytest.raises(TrainingError):
            assert_training_dataset(purpose)


def test_stress_books_are_score_only() -> None:
    assert_robustness_dataset("STRESS_TEST")
    assert_robustness_dataset("DRIFT_TEST")
    with pytest.raises(TrainingError):
        assert_robustness_dataset("BASELINE")


def test_target_prevalence_rounds_up_and_rejects_a_lower_share() -> None:
    plan = plan_target_prevalence(1_000, 5, 2)
    assert plan.additional_fraud == 16
    assert plan.resulting_fraud == 21
    assert plan.resulting_rows == 1_016
    assert plan.resulting_prevalence == round(21 / 1_016, 6)
    assert plan.resulting_prevalence >= 0.02
    exact = plan_target_prevalence(100, 5, 5)
    assert exact.additional_fraud == 0
    with pytest.raises(TrainingError, match="not removed"):
        plan_target_prevalence(100, 5, 4)
    with pytest.raises(TrainingError):
        plan_target_prevalence(100, 1, 99)


def test_additional_records_stay_inside_the_verified_pool() -> None:
    plan = plan_additional_records(100, 5, 10)
    assert plan.resulting_rows == 110
    assert plan.resulting_fraud == 15
    assert plan.resulting_prevalence == round(15 / 110, 6)
    with pytest.raises(TrainingError, match="were not copied"):
        plan_additional_records(100, 5, 1_751)
    with pytest.raises(TrainingError):
        plan_additional_records(100, 5, -1)


def test_customer_groups_do_not_cross_folds() -> None:
    transaction_ids = np.arange(40)
    customers = np.repeat(np.arange(10), 4)
    labels = np.zeros(40, dtype=int)
    labels[:4] = 1
    partition = customer_group_partition(transaction_ids, labels, customers, seed=3)
    assert partition.overlap_count() == 0
    owner: dict[int, str] = {}
    folds = {
        "train": partition.train_ids,
        "validation": partition.validation_ids,
        "test": partition.test_ids,
    }
    for fold_name, identifiers in folds.items():
        assert identifiers
        for transaction_id in identifiers:
            customer = int(customers[int(transaction_id)])
            assert owner.get(customer, fold_name) == fold_name
            owner[customer] = fold_name
    assert len(owner) == 10
    with pytest.raises(TrainingError, match="five customers"):
        customer_group_partition(np.arange(4), np.zeros(4), np.arange(4), seed=1)


def test_an_incident_cannot_be_copied_into_two_roles() -> None:
    labels = np.array([1] * 20 + [0] * 80)
    partition = stratified_partition(np.arange(100), labels, seed=1)
    with pytest.raises(TrainingError, match="collide"):
        assert_isolated(partition, (partition.train_ids[0],))
    with pytest.raises(TrainingError, match="repeats"):
        assert_isolated(partition, (9_000_000, 9_000_000))
    assert_isolated(partition, (9_000_000,))


def test_metrics_reconcile_and_name_undefined_curves() -> None:
    measured = evaluate_scores(
        np.array([0, 0, 1, 1]),
        np.array([0.1, 0.2, 0.8, 0.9]),
        np.array([100, 100, 500, 700]),
        0.5,
        np.array([1, 2, 3, 4]),
    )
    matrix = measured["confusion_matrix"]
    assert sum(matrix.values()) == measured["rows"] == 4
    assert matrix["true_positive"] + matrix["false_positive"] == measured["alert_volume"]
    assert measured["confirmed_fraud_value_cents"] == 1_200
    assert measured["missed_fraud_value_cents"] == 0
    assert measured["flagged_value_cents"] == 1_200
    assert measured["alerts_per_thousand"] == 500.0
    assert measured["prevalence"] == 0.5
    assert measured["recall_at_k"]["recall"] == 1.0
    workload = investigative_workload(measured, 8)
    assert workload["investigations_per_detected_fraudulent_transaction"] == 1.0
    assert workload["estimated_review_minutes"] == 16.0
    assert "not a realized loss" in str(workload["value_label"])
    undefined = evaluate_scores(
        np.zeros(4, dtype=int),
        np.array([0.1, 0.2, 0.3, 0.4]),
        np.array([10, 10, 10, 10]),
        0.5,
        np.array([1, 2, 3, 4]),
    )
    assert undefined["roc_auc"] is None
    assert any("ROC-AUC" in note for note in undefined["undefined_metrics"])


def test_experiments_cannot_write_the_published_model(tmp_path: Path) -> None:
    published = tmp_path / "reports" / "model"
    published.mkdir(parents=True)
    (published / "metrics.json").write_text("published", encoding="utf-8")
    with pytest.raises(TrainingError, match="reports/model"):
        assert_experiment_directory(published, tmp_path)
    assert (published / "metrics.json").read_text(encoding="utf-8") == "published"


def test_locked_test_is_rejected_before_a_fit(tmp_path: Path) -> None:
    request = _request(dataset_purpose="LOCKED_TEST")
    with pytest.raises(TrainingError, match="LOCKED_TEST"):
        execute_experiment(
            request,
            tmp_path / "missing.db",
            tmp_path / "experiments",
            tmp_path,
            datetime.now(UTC),
        )
    assert not (tmp_path / "experiments").exists()


def test_registry_approval_rolls_back_without_copying_files(tmp_path: Path) -> None:
    registry = ExperimentRegistry(tmp_path)
    first = _completed("aaaa")
    second = _completed("bbbb")
    registry.save_run(first)
    registry.save_run(second)
    registry.set_approval("aaaa", "APPROVED_FOR_DEMO")
    registry.set_approval("bbbb", "APPROVED_FOR_DEMO")
    entries = registry.entries()
    assert entries["bbbb"]["approval_status"] == "APPROVED_FOR_DEMO"
    assert entries["aaaa"]["approval_status"] == "VALIDATED"
    restored = registry.rollback()
    entries = registry.entries()
    assert restored == "aaaa"
    assert entries["aaaa"]["approval_status"] == "APPROVED_FOR_DEMO"
    assert entries["bbbb"]["approval_status"] == "EXPERIMENTAL"
    assert list(tmp_path.glob("*.joblib")) == []


def test_a_cancelled_configuration_can_be_replaced_by_an_explicit_run(tmp_path: Path) -> None:
    request = _request()
    cancelled = cancel_experiment(request, tmp_path, tmp_path)
    assert cancelled["run_status"] == "CANCELLED"
    completed = _completed(experiment_id(request))
    stored = ExperimentRegistry(tmp_path).save_run(completed)
    assert stored["run_status"] == "COMPLETED"


def test_completed_runs_are_not_overwritten(tmp_path: Path) -> None:
    registry = ExperimentRegistry(tmp_path)
    original = _completed("cccc")
    registry.save_run(original)
    replacement = _completed("cccc")
    replacement["name"] = "changed"
    stored = registry.save_run(replacement)
    assert stored["name"] == "unit"


def test_different_populations_are_not_ranked_together() -> None:
    left = {
        "dataset_id": "a",
        "dataset_fingerprint": "f",
        "partition": "stratified",
        "authorize_final_test": False,
    }
    right = {**left, "dataset_id": "b"}
    compatible, reason = comparisons_are_compatible(left, right)
    assert compatible is False
    assert "not ranked" in reason
    same, note = comparisons_are_compatible(left, dict(left))
    assert same is True
    assert "Same dataset" in note


def test_experiment_page_starts_training_only_from_its_button() -> None:
    source = Path("dashboard/experiment_pages.py").read_text(encoding="utf-8")
    assert "Start training" in source
    assert "run_training(" not in source
    assert "reports/model" in source


def _completed(identifier: str) -> dict[str, object]:
    return {
        "experiment_id": identifier,
        "name": "unit",
        "run_status": "COMPLETED",
        "approval_status": "EXPERIMENTAL",
        "model": "logistic_regression",
        "model_artifact_fingerprint": "none",
        "dataset_id": "dataset",
        "dataset_fingerprint": "abc",
        "partition": "stratified",
        "authorize_final_test": False,
    }
