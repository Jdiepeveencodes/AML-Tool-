"""Controlled training experiments that do not replace the published model.

The operations console keeps reading ``reports/model``. An experiment writes
only under the directory it is given, and that directory cannot be the
published model folder.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, precision_recall_curve, roc_curve
from sklearn.pipeline import Pipeline

from sentinel.data.dataset_manifest import DatasetManifest
from sentinel.data.generation_config import GENERATOR_VERSION
from sentinel.data.generation_engine import _git_commit
from sentinel.exceptions import TrainingError
from sentinel.features.point_in_time import (
    FORBIDDEN_FEATURE_COLUMNS,
    MODEL_CATEGORICAL,
    MODEL_INPUT_COLUMNS,
    MODEL_NUMERIC,
    build_feature_frame,
)
from sentinel.ml.augment import CONFIRMED_AUGMENTATION_COUNT, build_augmentation
from sentinel.ml.augmentation_plan import (
    AugmentationPlan,
    plan_additional_records,
    plan_target_prevalence,
)
from sentinel.ml.eligibility import (
    FINAL_EVALUATION_PURPOSES,
    ROBUSTNESS_PURPOSES,
    assert_training_dataset,
)
from sentinel.ml.metrics import choose_threshold, evaluate_scores
from sentinel.ml.splits import (
    Partition,
    assert_isolated,
    chronological_partition,
    customer_group_partition,
    stratified_partition,
)
from sentinel.ml.train import (
    MODEL_NAMES,
    SCORE_KIND,
    _binary_frame,
    _preprocessor,
    _score,
)
from sentinel.ml.workload import investigative_workload

RUN_STATUSES = (
    "CONFIGURED",
    "VALIDATED",
    "TRAINING",
    "EVALUATING",
    "COMPLETED",
    "FAILED",
    "CANCELLED",
)
APPROVAL_STATUSES = (
    "EXPERIMENTAL",
    "VALIDATED",
    "APPROVED_FOR_DEMO",
    "REJECTED",
    "ARCHIVED",
)
PARTITIONS = ("stratified", "chronological", "customer_group")
CLASS_WEIGHTS = ("none", "balanced")

PARTITION_NOTES = {
    "stratified": (
        "Coursera design: an 80/20 development and test split, with validation "
        "equal to 25% of the development rows. Stratified on confirmed fraud."
    ),
    "chronological": (
        "Future-transaction question: the earliest 60% train, the next 20% "
        "select the threshold, and the last 20% are held out."
    ),
    "customer_group": (
        "New-customer question: whole customers are held out. This split is not "
        "forced to match the stratified fraud rate."
    ),
}

_KNOWN_LIMITATIONS = (
    "Trained on synthetic records. This does not establish real-world banking effectiveness.",
    "Classifier scores are uncalibrated. Isolation Forest scores are anomaly scores.",
    "The published operations model in reports/model is not replaced.",
    "Suspicious-only rows are excluded from the binary matrix.",
    "A target prevalence below the current training prevalence is rejected.",
)


@dataclass(frozen=True)
class ExperimentRequest:
    """One explicit training configuration. Sliders do not start a fit."""

    name: str
    dataset_id: str
    dataset_purpose: str
    dataset_fingerprint: str
    generator_version: str
    partition: str
    model: str
    seed: int
    class_weight: str
    n_estimators: int
    mode: str
    additional_fraud: int
    target_percent: float
    authorize_final_test: bool
    influenced_by_prior_final_test: bool


def experiment_id(request: ExperimentRequest) -> str:
    """Identity of the fit. Review-time assumptions are not part of it."""
    payload = {
        "dataset_id": request.dataset_id,
        "dataset_fingerprint": request.dataset_fingerprint,
        "partition": request.partition,
        "model": request.model,
        "seed": request.seed,
        "class_weight": request.class_weight,
        "n_estimators": request.n_estimators,
        "mode": request.mode,
        "additional_fraud": request.additional_fraud,
        "target_percent": request.target_percent,
        "authorize_final_test": request.authorize_final_test,
        "influenced_by_prior_final_test": request.influenced_by_prior_final_test,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()[:16]


def assert_experiment_directory(output_dir: Path, project_root: Path) -> None:
    """Refuse the published model directory and the processed data directory."""
    resolved = output_dir.resolve()
    published = (project_root / "reports" / "model").resolve()
    processed = (project_root / "data" / "processed").resolve()
    if resolved == published or published in resolved.parents:
        raise TrainingError(
            "Experiments cannot write reports/model. The operations console keeps that model."
        )
    if resolved == processed or processed in resolved.parents:
        raise TrainingError("Experiments cannot write data/processed.")


class ExperimentRegistry:
    """Approval state for completed experiments. It does not copy model files."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.path = root / "registry.json"

    def entries(self) -> dict[str, dict[str, object]]:
        if not self.path.is_file():
            return {}
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        return {str(key): value for key, value in raw.items()}

    def save_run(self, payload: dict[str, object]) -> dict[str, object]:
        """Store a run. A completed run is not overwritten."""
        identifier = str(payload["experiment_id"])
        current = self.entries()
        existing = current.get(identifier)
        if existing and existing.get("run_status") == "COMPLETED":
            return existing
        if "approval_status" not in payload:
            payload["approval_status"] = "EXPERIMENTAL"
        if existing and existing.get("approval_status"):
            payload["approval_status"] = existing["approval_status"]
            payload["previous_active_id"] = existing.get("previous_active_id")
        current[identifier] = payload
        self._write(current)
        return payload

    def set_approval(self, experiment_id: str, status: str) -> dict[str, object]:
        """Change approval. Approving a demo model demotes the previous one."""
        if status not in APPROVAL_STATUSES:
            raise TrainingError(f"Unknown approval status {status}.")
        current = self.entries()
        entry = current.get(experiment_id)
        if entry is None:
            raise TrainingError(f"No experiment {experiment_id}.")
        if entry.get("run_status") != "COMPLETED":
            raise TrainingError("Only a completed experiment can change approval status.")
        if status == "APPROVED_FOR_DEMO":
            previous = _current_demo_model(current)
            if previous and previous != experiment_id:
                current[previous]["approval_status"] = "VALIDATED"
                entry["previous_active_id"] = previous
            elif previous == experiment_id:
                entry["previous_active_id"] = entry.get("previous_active_id")
        entry["approval_status"] = status
        current[experiment_id] = entry
        self._write(current)
        return entry

    def rollback(self) -> str:
        """Restore the previously approved demo model. Files are not moved."""
        current = self.entries()
        active = _current_demo_model(current)
        if active is None:
            raise TrainingError("No demo-approved experiment to roll back.")
        previous = current[active].get("previous_active_id")
        if not previous or previous not in current:
            raise TrainingError("This experiment has no previous demo model to restore.")
        current[active]["approval_status"] = "EXPERIMENTAL"
        current[str(previous)]["approval_status"] = "APPROVED_FOR_DEMO"
        self._write(current)
        return str(previous)

    def _write(self, payload: dict[str, dict[str, object]]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
        self.path.write_text(text, encoding="utf-8")


def cancel_experiment(
    request: ExperimentRequest,
    output_dir: Path,
    project_root: Path,
) -> dict[str, object]:
    """Cancel a configuration that has not been trained. A completed run stays."""
    assert_experiment_directory(output_dir, project_root)
    identifier = experiment_id(request)
    registry = ExperimentRegistry(output_dir)
    existing = registry.entries().get(identifier)
    if existing and existing.get("run_status") == "COMPLETED":
        raise TrainingError("A completed experiment cannot be cancelled.")
    payload: dict[str, object] = {
        "experiment_id": identifier,
        "name": request.name,
        "run_status": "CANCELLED",
        "approval_status": "EXPERIMENTAL",
        "state_log": [_state("CONFIGURED"), _state("VALIDATED"), _state("CANCELLED")],
        "dataset_id": request.dataset_id,
        "model": request.model,
        "model_artifact_fingerprint": "none",
        "note": "Training had not started. No model was fit.",
    }
    registry.save_run(payload)
    return payload


def validate_configuration(
    request: ExperimentRequest,
    database_path: Path,
) -> dict[str, object]:
    """Check eligibility and the augmentation count without fitting a model."""
    _require_request(request)
    frames = _load(database_path)
    binary, customers = _population(frames)
    partition = _partition(binary, customers, request.partition, request.seed)
    assert_isolated(partition)
    labeled = binary.set_index("transaction_id")
    fraud = int(labeled.loc[list(partition.train_ids), "is_confirmed_fraud"].sum())
    plan = _plan(request, len(partition.train_ids), fraud)
    return {
        "run_status": "VALIDATED",
        "experiment_id": experiment_id(request),
        "partition": request.partition,
        "partition_note": PARTITION_NOTES[request.partition],
        "train_rows": len(partition.train_ids),
        "validation_rows": len(partition.validation_ids),
        "test_rows": len(partition.test_ids),
        "train_fraud": plan.existing_fraud,
        "plan": _plan_dict(plan),
        "suspected_rows_excluded": int(
            (frames["labels"]["label_role"] == "suspected_activity").sum()
        ),
    }


def execute_experiment(
    request: ExperimentRequest,
    database_path: Path,
    output_dir: Path,
    project_root: Path,
    simulation_end: datetime,
    manifest: DatasetManifest | None = None,
) -> dict[str, object]:
    """Fit one implemented model after an explicit call. Does not publish it."""
    assert_experiment_directory(output_dir, project_root)
    _require_request(request)
    if manifest is not None:
        _require_manifest(request, manifest)
    identifier = experiment_id(request)
    registry = ExperimentRegistry(output_dir)
    existing = registry.entries().get(identifier)
    if existing and existing.get("run_status") == "COMPLETED":
        return existing
    started = time.perf_counter()
    log = [_state("CONFIGURED"), _state("VALIDATED")]
    try:
        record = _fit_experiment(
            request,
            database_path,
            output_dir,
            project_root,
            simulation_end,
            identifier,
            log,
            started,
        )
    except (TrainingError, ValueError, OSError) as exc:
        failed = _failed_record(request, identifier, log, str(exc))
        registry.save_run(failed)
        raise
    return registry.save_run(record)


def score_frozen(
    experiment_id_value: str,
    output_dir: Path,
    database_path: Path,
    *,
    dataset_id: str,
    dataset_purpose: str,
    dataset_fingerprint: str,
    authorized: bool,
) -> dict[str, object]:
    """Score a completed model without fitting or choosing a new threshold."""
    registry = ExperimentRegistry(output_dir)
    entry = registry.entries().get(experiment_id_value)
    if entry is None or entry.get("run_status") != "COMPLETED":
        raise TrainingError("Frozen scoring requires a completed experiment.")
    if dataset_purpose in FINAL_EVALUATION_PURPOSES and not authorized:
        raise TrainingError(
            "Scoring a locked or independent dataset requires an explicit authorization."
        )
    if dataset_purpose not in FINAL_EVALUATION_PURPOSES | ROBUSTNESS_PURPOSES:
        raise TrainingError(
            "Frozen scoring accepts LOCKED_TEST, INDEPENDENT_HOLDOUT, STRESS_TEST, or DRIFT_TEST."
        )
    before = entry.get("model_artifact_fingerprint")
    measured = _score_population(entry, output_dir, database_path)
    if entry.get("model_artifact_fingerprint") != before:
        raise TrainingError("Frozen scoring changed the model artifact.")
    measured["dataset_id"] = dataset_id
    measured["dataset_purpose"] = dataset_purpose
    measured["dataset_fingerprint"] = dataset_fingerprint
    measured["threshold"] = entry["threshold"]
    measured["refit"] = False
    if dataset_purpose in ROBUSTNESS_PURPOSES:
        reference = entry["validation"]["recall"]
        observed = measured["recall"]
        measured["recall_change"] = (
            None
            if reference is None or observed is None
            else round(float(observed) - float(reference), 6)
        )
        measured["note"] = (
            "The model and threshold were not refit. "
            "The generator does not inject missingness, drift, or a custom channel mix. "
            "This score is the frozen model on the selected stress or drift book."
        )
    else:
        measured["note"] = (
            "Authorized final evaluation of a frozen model. "
            "An independent synthetic holdout does not establish real-world banking effectiveness. "
            "If this result changes later training, record that the evaluation was contaminated "
            "and use a new independent holdout."
        )
    evaluations = list(entry.get("frozen_evaluations", []))
    evaluations.append(measured)
    entry["frozen_evaluations"] = evaluations
    _replace_completed(registry, entry)
    return measured


def comparisons_are_compatible(
    left: dict[str, object],
    right: dict[str, object],
) -> tuple[bool, str]:
    """Same evaluation population is required before metrics are ranked together."""
    checks = (
        ("dataset_id", "training datasets differ"),
        ("dataset_fingerprint", "dataset fingerprints differ"),
        ("partition", "partition designs differ"),
        ("authorize_final_test", "final-test authorization differs"),
    )
    for key, reason in checks:
        if left.get(key) != right.get(key):
            return False, f"Metrics are not ranked together: {reason}."
    return True, "Same dataset, fingerprint, partition, and final-test authorization."


def _fit_experiment(
    request: ExperimentRequest,
    database_path: Path,
    output_dir: Path,
    project_root: Path,
    simulation_end: datetime,
    identifier: str,
    log: list[dict[str, str]],
    started: float,
) -> dict[str, object]:
    frames = _load(database_path)
    features = build_feature_frame(
        frames["transactions"],
        frames["accounts"],
        frames["customers"],
        frames["devices"],
        frames["events"],
    )
    leaked = FORBIDDEN_FEATURE_COLUMNS.intersection(features.columns)
    if leaked:
        raise TrainingError(f"Feature frame contains forbidden columns: {sorted(leaked)}")
    binary, customers = _population(frames, features)
    partition = _partition(binary, customers, request.partition, request.seed)
    labeled = binary.set_index("transaction_id")
    fraud = int(labeled.loc[list(partition.train_ids), "is_confirmed_fraud"].sum())
    plan = _plan(request, len(partition.train_ids), fraud)
    extra_ids: tuple[int, ...] = ()
    x_extra = None
    if plan.additional_fraud:
        confirmed, _records = build_augmentation(request.seed, simulation_end)
        confirmed = confirmed.sort_values("transaction_id", kind="mergesort")
        chosen = confirmed.head(plan.additional_fraud)
        if len(chosen) != plan.additional_fraud:
            raise TrainingError("The augmentation pool is shorter than the verified prefix.")
        extra_ids = tuple(int(value) for value in chosen["transaction_id"].tolist())
        x_extra = chosen.loc[:, list(MODEL_INPUT_COLUMNS)].reset_index(drop=True)
    assert_isolated(partition, extra_ids)
    log.append(_state("TRAINING"))
    x_train, y_train, train_ids = _fold(labeled, partition.train_ids)
    x_val, y_val, val_amounts, val_ids = _fold_scored(labeled, partition.validation_ids)
    x_test, y_test, test_amounts, test_ids = _fold_scored(labeled, partition.test_ids)
    if x_extra is not None:
        x_train = pd.concat([x_train, x_extra], ignore_index=True)
        y_train = np.concatenate([y_train, np.ones(len(x_extra), dtype=int)])
    pipeline = _fit_one(request, x_train, y_train)
    log.append(_state("EVALUATING"))
    val_scores = _score(request.model, pipeline, x_val)
    threshold = choose_threshold(y_val, val_scores)
    validation = evaluate_scores(y_val, val_scores, val_amounts, threshold, val_ids)
    final_test: dict[str, object] | None = None
    final_note = "Final test was not scored. Authorize it only for a selected candidate."
    if request.authorize_final_test:
        test_scores = _score(request.model, pipeline, x_test)
        final_test = evaluate_scores(y_test, test_scores, test_amounts, threshold, test_ids)
        final_note = (
            "Final test was scored once at the validation threshold. "
            "Do not keep tuning against this result."
        )
    artifact, fingerprint, size = _write_artifact(
        output_dir, identifier, request.model, pipeline
    )
    curves = _curves(y_val, val_scores)
    importance = _importance(request.model, pipeline)
    calibration = _calibration(request.model, y_val, val_scores)
    suspected = int((frames["labels"]["label_role"] == "suspected_activity").sum())
    log.append(_state("COMPLETED"))
    limitations = list(_KNOWN_LIMITATIONS)
    if request.influenced_by_prior_final_test:
        limitations.append(
            "The user recorded that a prior final test influenced this configuration. "
            "That evaluation is contaminated. Use a new independent holdout."
        )
    return {
        "experiment_id": identifier,
        "model_version": identifier,
        "name": request.name,
        "run_status": "COMPLETED",
        "approval_status": "EXPERIMENTAL",
        "state_log": log,
        "trained_at": _now(),
        "training_seconds": round(time.perf_counter() - started, 3),
        "model": request.model,
        "score_kind": SCORE_KIND[request.model],
        "score_note": _score_note(request.model),
        "model_parameters": _parameters(request, y_train),
        "class_weight": request.class_weight,
        "seed": request.seed,
        "partition": request.partition,
        "partition_note": PARTITION_NOTES[request.partition],
        "dataset_id": request.dataset_id,
        "dataset_purpose": request.dataset_purpose,
        "dataset_fingerprint": request.dataset_fingerprint,
        "generator_version": request.generator_version or GENERATOR_VERSION,
        "source_code_version": _git_commit(project_root),
        "feature_columns": list(MODEL_INPUT_COLUMNS),
        "preprocessing": {
            "numeric": "StandardScaler fit on the training matrix only",
            "categorical": "OneHotEncoder with unknown categories ignored",
            "categorical_columns": list(MODEL_CATEGORICAL),
        },
        "augmentation": _plan_dict(plan),
        "train_id_fingerprint": _id_fingerprint(partition.train_ids),
        "validation_id_fingerprint": _id_fingerprint(partition.validation_ids),
        "test_id_fingerprint": _id_fingerprint(partition.test_ids),
        "augmentation_id_fingerprint": _id_fingerprint(extra_ids),
        "training_rows": int(len(x_train)),
        "baseline_training_rows": len(partition.train_ids),
        "training_fraud": int(y_train.sum()),
        "training_prevalence": round(float(y_train.mean()), 6),
        "validation_rows": len(partition.validation_ids),
        "test_rows": len(partition.test_ids),
        "test_positives": int(y_test.sum()),
        "suspected_rows_excluded": suspected,
        "threshold": threshold,
        "threshold_selected_on": "validation",
        "authorize_final_test": request.authorize_final_test,
        "influenced_by_prior_final_test": request.influenced_by_prior_final_test,
        "validation": validation,
        "final_test": final_test,
        "final_test_note": final_note,
        "validation_curves": curves,
        "feature_importance": importance,
        "calibration": calibration,
        "model_artifact": artifact,
        "model_artifact_fingerprint": fingerprint,
        "model_artifact_bytes": size,
        "known_limitations": limitations,
        "training_transaction_ids_include_test": False,
        "amount_cents_scaler_mean": _scaler_mean(pipeline, x_train),
    }


def _population(
    frames: dict[str, pd.DataFrame],
    features: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, np.ndarray]:
    built = features
    if built is None:
        built = build_feature_frame(
            frames["transactions"],
            frames["accounts"],
            frames["customers"],
            frames["devices"],
            frames["events"],
        )
    binary = _binary_frame(built, frames["labels"], frames["transactions"])
    accounts = frames["accounts"][["account_id", "customer_id"]]
    mapping = frames["transactions"][["transaction_id", "account_id"]].merge(
        accounts, on="account_id", how="left"
    )
    customers = (
        mapping.drop_duplicates("transaction_id")
        .set_index("transaction_id")
        .loc[binary["transaction_id"], "customer_id"]
        .to_numpy()
    )
    return binary, customers


def _partition(
    binary: pd.DataFrame,
    customers: np.ndarray,
    name: str,
    seed: int,
) -> Partition:
    ids = binary["transaction_id"].to_numpy()
    labels = binary["is_confirmed_fraud"].to_numpy()
    if name == "stratified":
        return stratified_partition(ids, labels, seed)
    if name == "chronological":
        return chronological_partition(binary.loc[:, ["transaction_id", "timestamp"]], labels)
    if name == "customer_group":
        return customer_group_partition(ids, labels, customers, seed)
    raise TrainingError(f"Unknown partition {name}.")


def _plan(request: ExperimentRequest, rows: int, fraud: int) -> AugmentationPlan:
    if request.mode == "additional":
        return plan_additional_records(rows, fraud, request.additional_fraud)
    if request.mode == "prevalence":
        return plan_target_prevalence(rows, fraud, request.target_percent)
    raise TrainingError("Augmentation mode must be additional or prevalence.")


def _fit_one(
    request: ExperimentRequest,
    x_train: pd.DataFrame,
    y_train: np.ndarray,
) -> Pipeline | None:
    if np.unique(y_train).size < 2 and request.model != "majority_class":
        raise TrainingError("The training matrix has one class, so the model was not fit.")
    name = request.model
    if name == "majority_class":
        return None
    if name == "logistic_regression":
        weight = None if request.class_weight == "none" else "balanced"
        estimator = LogisticRegression(
            max_iter=1_000,
            class_weight=weight,
            random_state=request.seed,
        )
        pipeline = Pipeline([("prep", _preprocessor()), ("model", estimator)])
        pipeline.fit(x_train, y_train)
        return pipeline
    if name == "random_forest":
        weight = None if request.class_weight == "none" else "balanced_subsample"
        estimator = RandomForestClassifier(
            n_estimators=request.n_estimators,
            max_depth=12,
            min_samples_leaf=5,
            class_weight=weight,
            random_state=request.seed,
            n_jobs=1,
        )
        pipeline = Pipeline([("prep", _preprocessor()), ("model", estimator)])
        pipeline.fit(x_train, y_train)
        return pipeline
    if name == "isolation_forest":
        contamination = min(0.5, max(float(np.mean(y_train)), 0.001))
        estimator = IsolationForest(
            n_estimators=request.n_estimators,
            contamination=contamination,
            random_state=request.seed,
            n_jobs=1,
        )
        pipeline = Pipeline([("prep", _preprocessor()), ("model", estimator)])
        pipeline.fit(x_train)
        return pipeline
    raise TrainingError(f"Unknown model '{name}'.")


def _fold(
    labeled: pd.DataFrame, ids: tuple[int, ...]
) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    ordered = labeled.loc[list(ids)]
    features = ordered.loc[:, list(MODEL_INPUT_COLUMNS)].reset_index(drop=True)
    labels = ordered["is_confirmed_fraud"].to_numpy(dtype=int)
    return features, labels, np.asarray(list(ids), dtype=np.int64)


def _fold_scored(
    labeled: pd.DataFrame, ids: tuple[int, ...]
) -> tuple[pd.DataFrame, np.ndarray, np.ndarray, np.ndarray]:
    features, labels, id_array = _fold(labeled, ids)
    amounts = labeled.loc[list(ids), "amount_cents"].to_numpy(dtype=np.int64)
    return features, labels, amounts, id_array


def _write_artifact(
    output_dir: Path,
    identifier: str,
    model: str,
    pipeline: Pipeline | None,
) -> tuple[str, str, int]:
    if pipeline is None:
        return "", "none", 0
    path = output_dir / identifier / "model.joblib"
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipeline, path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return str(path.relative_to(output_dir)), digest, path.stat().st_size


def assert_artifact(output_dir: Path, record: dict[str, object]) -> None:
    """Reload a saved model and require the recorded fingerprint."""
    relative = str(record["model_artifact"])
    expected = str(record["model_artifact_fingerprint"])
    if record["model"] == "majority_class":
        if expected != "none":
            raise TrainingError("Majority class does not have a model artifact.")
        return
    path = output_dir / relative
    if not path.is_file():
        raise TrainingError("The model artifact is missing.")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != expected:
        raise TrainingError("The model artifact fingerprint does not match the registry.")
    loaded = joblib.load(path)
    if not hasattr(loaded, "predict"):
        raise TrainingError("The model artifact does not load as a pipeline.")


def _score_population(
    entry: dict[str, object],
    output_dir: Path,
    database_path: Path,
) -> dict[str, object]:
    frames = _load(database_path)
    binary, _customers = _population(frames)
    labeled = binary.set_index("transaction_id")
    features = labeled.loc[:, list(MODEL_INPUT_COLUMNS)].reset_index(drop=True)
    labels = labeled["is_confirmed_fraud"].to_numpy(dtype=int)
    amounts = labeled["amount_cents"].to_numpy(dtype=np.int64)
    ids = labeled.index.to_numpy()
    pipeline = None
    if entry["model"] != "majority_class":
        pipeline = joblib.load(output_dir / str(entry["model_artifact"]))
    scores = _score(str(entry["model"]), pipeline, features)
    threshold = float(entry["threshold"])
    return evaluate_scores(labels, scores, amounts, threshold, ids)


def _replace_completed(registry: ExperimentRegistry, entry: dict[str, object]) -> None:
    """Update frozen-evaluation notes on a completed run without replacing the model."""
    current = registry.entries()
    identifier = str(entry["experiment_id"])
    stored = current.get(identifier)
    if stored is None or stored.get("model_artifact_fingerprint") != entry.get(
        "model_artifact_fingerprint"
    ):
        raise TrainingError("Frozen scoring cannot replace the model fingerprint.")
    current[identifier] = entry
    registry._write(current)


def _curves(labels: np.ndarray, scores: np.ndarray) -> dict[str, object]:
    y = np.asarray(labels).astype(int)
    ranked = np.asarray(scores, dtype=float)
    if np.unique(y).size < 2 or np.unique(ranked).size < 2:
        return {
            "precision_recall": [],
            "roc": [],
            "note": "A curve is undefined when the population has one class or one score.",
        }
    precision, recall, _thresholds = precision_recall_curve(y, ranked)
    fpr, tpr, _roc_thresholds = roc_curve(y, ranked)
    return {
        "precision_recall": _downsample(recall, precision),
        "roc": _downsample(fpr, tpr),
        "note": "Curves use the validation population. They are not the final test.",
    }


def _downsample(
    x_values: np.ndarray,
    y_values: np.ndarray,
    limit: int = 80,
) -> list[dict[str, float]]:
    count = len(x_values)
    if count <= limit:
        indexes = range(count)
    else:
        indexes = np.linspace(0, count - 1, limit).astype(int)
    return [
        {"x": round(float(x_values[index]), 6), "y": round(float(y_values[index]), 6)}
        for index in indexes
    ]


def _importance(model: str, pipeline: Pipeline | None) -> list[dict[str, object]]:
    if pipeline is None or model not in {"logistic_regression", "random_forest"}:
        return []
    names = list(pipeline.named_steps["prep"].get_feature_names_out())
    estimator = pipeline.named_steps["model"]
    if model == "random_forest":
        values = estimator.feature_importances_
    else:
        values = estimator.coef_.ravel()
    rows = [
        {"feature": name.split("__", 1)[-1], "value": round(float(value), 6)}
        for name, value in zip(names, values, strict=True)
    ]
    rows.sort(key=lambda item: abs(float(item["value"])), reverse=True)
    return rows[:12]


def _calibration(model: str, labels: np.ndarray, scores: np.ndarray) -> dict[str, object]:
    if model not in {"logistic_regression", "random_forest"}:
        return {
            "brier_score": None,
            "bins": [],
            "note": "Calibration is not defined for a constant score or an anomaly score.",
        }
    clipped = np.clip(np.asarray(scores, dtype=float), 0.0, 1.0)
    y = np.asarray(labels).astype(int)
    if np.unique(y).size < 2:
        return {
            "brier_score": None,
            "bins": [],
            "note": "Calibration is undefined when the validation population has one class.",
        }
    edges = np.linspace(0.0, 1.0, 6)
    bins = []
    for index in range(5):
        if index == 4:
            mask = (clipped >= edges[index]) & (clipped <= edges[index + 1])
        else:
            mask = (clipped >= edges[index]) & (clipped < edges[index + 1])
        count = int(mask.sum())
        if count == 0:
            continue
        bins.append(
            {
                "bin_low": round(float(edges[index]), 2),
                "bin_high": round(float(edges[index + 1]), 2),
                "count": count,
                "mean_score": round(float(clipped[mask].mean()), 6),
                "observed_fraud_rate": round(float(y[mask].mean()), 6),
            }
        )
    return {
        "brier_score": round(float(brier_score_loss(y, clipped)), 6),
        "bins": bins,
        "note": (
            "Brier score and bins describe uncalibrated classifier scores. "
            "They are not calibrated fraud probabilities."
        ),
    }


def _parameters(request: ExperimentRequest, y_train: np.ndarray) -> dict[str, object]:
    if request.model == "logistic_regression":
        return {
            "max_iter": 1000,
            "class_weight": None if request.class_weight == "none" else "balanced",
            "n_estimators_ignored": request.n_estimators,
        }
    if request.model == "random_forest":
        return {
            "n_estimators": request.n_estimators,
            "max_depth": 12,
            "min_samples_leaf": 5,
            "class_weight": None if request.class_weight == "none" else "balanced_subsample",
        }
    if request.model == "isolation_forest":
        return {
            "n_estimators": request.n_estimators,
            "contamination": round(min(0.5, max(float(np.mean(y_train)), 0.001)), 6),
            "class_weight": "ignored",
            "training_population": "eligible labeled training rows plus any confirmed augmentation",
        }
    return {"score": "constant zero"}


def _scaler_mean(pipeline: Pipeline | None, x_train: pd.DataFrame) -> float | None:
    if pipeline is None or "prep" not in pipeline.named_steps:
        return None
    scaler = pipeline.named_steps["prep"].named_transformers_["num"]
    if not hasattr(scaler, "mean_"):
        return None
    index = list(MODEL_NUMERIC).index("amount_cents")
    training_mean = float(x_train["amount_cents"].mean())
    learned = float(scaler.mean_[index])
    if abs(learned - training_mean) > 1e-6:
        raise TrainingError("The amount scaler was not fit on the training matrix.")
    return round(learned, 6)


def _score_note(model: str) -> str:
    if model == "isolation_forest":
        return "Higher means more anomalous. This is not a probability of confirmed fraud."
    if model == "majority_class":
        return "Constant zero. This is not a probability of confirmed fraud."
    return "Uncalibrated classifier score. This is not a calibrated fraud probability."


def _plan_dict(plan: AugmentationPlan) -> dict[str, object]:
    return {
        "mode": plan.mode,
        "existing_rows": plan.existing_rows,
        "existing_fraud": plan.existing_fraud,
        "additional_fraud": plan.additional_fraud,
        "resulting_rows": plan.resulting_rows,
        "resulting_fraud": plan.resulting_fraud,
        "existing_prevalence": plan.existing_prevalence,
        "resulting_prevalence": plan.resulting_prevalence,
        "pool_limit": CONFIRMED_AUGMENTATION_COUNT,
        "note": plan.note,
    }


def _require_request(request: ExperimentRequest) -> None:
    assert_training_dataset(request.dataset_purpose)
    if request.model not in MODEL_NAMES:
        raise TrainingError(f"Unsupported model {request.model}.")
    if request.partition not in PARTITIONS:
        raise TrainingError(f"Unsupported partition {request.partition}.")
    if request.class_weight not in CLASS_WEIGHTS:
        raise TrainingError("Class weight must be none or balanced.")
    if type(request.seed) is not int or type(request.n_estimators) is not int:
        raise TrainingError("Seed and tree count must be integers.")
    if request.n_estimators < 1 or request.n_estimators > 200:
        raise TrainingError("Tree count must be from 1 through 200.")
    if request.mode not in {"additional", "prevalence"}:
        raise TrainingError("Augmentation mode must be additional or prevalence.")


def _require_manifest(request: ExperimentRequest, manifest: DatasetManifest) -> None:
    if manifest.dataset_id != request.dataset_id:
        raise TrainingError("The manifest does not match the selected dataset.")
    if manifest.status != "VALIDATED" or not manifest.validation_ok:
        raise TrainingError("Only a validated dataset can be used for an experiment.")
    fingerprint = str(manifest.fingerprints.get("sentinel.db", ""))
    if fingerprint != request.dataset_fingerprint:
        raise TrainingError("The dataset fingerprint does not match the manifest.")
    assert_training_dataset(manifest.purpose)


def _load(database_path: Path) -> dict[str, pd.DataFrame]:
    from sentinel.ml.train import load_modeling_frames

    return load_modeling_frames(SimpleNamespace(database_path=database_path))  # type: ignore[arg-type]


def _failed_record(
    request: ExperimentRequest,
    identifier: str,
    log: list[dict[str, str]],
    reason: str,
) -> dict[str, object]:
    log.append(_state("FAILED"))
    return {
        "experiment_id": identifier,
        "name": request.name,
        "run_status": "FAILED",
        "approval_status": "EXPERIMENTAL",
        "state_log": log,
        "failure_reason": reason,
        "dataset_id": request.dataset_id,
        "model": request.model,
        "model_artifact_fingerprint": "none",
    }


def _id_fingerprint(ids: tuple[int, ...]) -> str:
    payload = ",".join(str(value) for value in ids)
    return hashlib.sha256(payload.encode()).hexdigest()


def _state(name: str) -> dict[str, str]:
    return {"state": name, "at": _now()}


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _current_demo_model(entries: dict[str, dict[str, object]]) -> str | None:
    found = [
        key for key, value in entries.items() if value.get("approval_status") == "APPROVED_FOR_DEMO"
    ]
    if len(found) > 1:
        raise TrainingError("More than one experiment is approved for demo.")
    return found[0] if found else None


def workload_for(
    record: dict[str, object],
    review_minutes: float,
    *,
    final: bool = False,
) -> dict[str, object]:
    """Recompute the review estimate from stored metrics. This does not refit."""
    source = record["final_test"] if final else record["validation"]
    if not isinstance(source, dict):
        raise TrainingError("That evaluation was not scored.")
    result = investigative_workload(source, review_minutes)
    result["evaluation_dataset_id"] = record["dataset_id"]
    result["evaluation_population"] = "final_test" if final else "validation"
    result["confirmed_fraud_prevalence"] = source.get("prevalence")
    return result
