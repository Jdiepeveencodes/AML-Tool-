"""Fit the Phase 3 comparison on a held-out baseline book.

Thresholds are chosen on validation scores. Synthetic confirmed-fraud rows are
concatenated to training only. Money-mule rows stay out of the binary model.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sqlalchemy import delete, text

from sentinel.config import Settings, load_settings
from sentinel.data.constants import LABEL_CONFIRMED, LABEL_LEGITIMATE, LABEL_SUSPECTED
from sentinel.database.models import SyntheticTrainingRecord
from sentinel.database.session import make_engine
from sentinel.database.store import insert_frame
from sentinel.exceptions import ConfigError, TrainingError
from sentinel.features.point_in_time import (
    MODEL_CATEGORICAL,
    MODEL_NUMERIC,
    build_feature_frame,
)
from sentinel.logging_config import configure_logging, log_event
from sentinel.ml.augment import (
    CONFIRMED_AUGMENTATION_COUNT,
    MULE_AUGMENTATION_COUNT,
    build_augmentation,
)
from sentinel.ml.metrics import choose_threshold, evaluate_scores
from sentinel.ml.splits import Partition, chronological_partition, stratified_partition

SCORE_KIND = {
    "majority_class": "majority_score",
    "logistic_regression": "classifier_score",
    "random_forest": "classifier_score",
    "isolation_forest": "anomaly_score",
}
MODEL_NAMES = (
    "majority_class",
    "logistic_regression",
    "random_forest",
    "isolation_forest",
)


def run_training(
    settings: Settings,
    output_dir: Path,
    *,
    n_estimators: int = 100,
    save_models: bool = True,
) -> dict[str, object]:
    """Train, score, and write the measured comparison for one profile."""
    logger = configure_logging()
    frames = load_modeling_frames(settings)
    features = build_feature_frame(
        frames["transactions"],
        frames["accounts"],
        frames["customers"],
        frames["devices"],
        frames["events"],
    )
    binary = _binary_frame(features, frames["labels"], frames["transactions"])
    suspected = int((frames["labels"]["label_role"] == LABEL_SUSPECTED).sum())
    confirmed_features, records = build_augmentation(settings.seed, settings.simulation_end)
    _replace_training_records(settings.database_path, records)
    stratified = stratified_partition(
        binary["transaction_id"].to_numpy(),
        binary["is_confirmed_fraud"].to_numpy(),
        settings.seed,
    )
    chronological = chronological_partition(
        binary.loc[:, ["transaction_id", "timestamp"]],
        binary["is_confirmed_fraud"].to_numpy(),
    )
    report: dict[str, object] = {
        "profile": settings.profile.name,
        "seed": settings.seed,
        "binary_rows": int(len(binary)),
        "suspected_rows_excluded": suspected,
        "augmentation": {
            "confirmed_added_to_training": int(len(confirmed_features)),
            "suspected_money_mule_excluded_from_training": int(
                (records["label_role"] != LABEL_CONFIRMED).sum()
            ),
            "stored_records": int(len(records)),
        },
        "score_notes": {
            "majority_score": "Constant zero. Not a fraud probability.",
            "classifier_score": "Uncalibrated predict_proba from a classifier.",
            "anomaly_score": "Higher means more anomalous. Not a probability.",
            "operational_risk_score": "Not produced in Phase 3.",
        },
        "threshold_rule": (
            "Maximum validation F1. Ties prefer higher precision, then fewer alerts."
        ),
        "stratified": _evaluate_partition(
            binary,
            confirmed_features,
            stratified,
            settings.seed,
            n_estimators,
            output_dir / "models" / "stratified" if save_models else None,
        ),
        "chronological": _evaluate_partition(
            binary,
            confirmed_features,
            chronological,
            settings.seed,
            n_estimators,
            None,
        ),
    }
    if report["augmentation"]["confirmed_added_to_training"] != CONFIRMED_AUGMENTATION_COUNT:
        raise TrainingError("Confirmed augmentation count drifted from 1,750.")
    if (
        report["augmentation"]["suspected_money_mule_excluded_from_training"]
        != MULE_AUGMENTATION_COUNT
    ):
        raise TrainingError("Money-mule augmentation count drifted from 250.")
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "metrics.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    log_event(
        logger,
        "training_completed",
        profile=settings.profile.name,
        binary_rows=int(len(binary)),
        confirmed_augmentation=CONFIRMED_AUGMENTATION_COUNT,
        mule_excluded=MULE_AUGMENTATION_COUNT,
        n_estimators=n_estimators,
    )
    return report


def load_modeling_frames(settings: Settings) -> dict[str, pd.DataFrame]:
    """Read modeling columns. Customer contact fields are not selected."""
    if not settings.database_path.is_file():
        raise TrainingError(
            f"No database at {settings.database_path}. Generate the book before training."
        )
    engine = make_engine(settings.database_path)
    queries = {
        "customers": "SELECT customer_id, state FROM customers",
        "accounts": "SELECT account_id, customer_id, opened_at FROM accounts",
        "devices": "SELECT device_id, customer_id, enrolled_at, first_seen_at FROM devices",
        "events": ("SELECT account_id, counterparty_id, event_type, event_at FROM account_events"),
        "transactions": (
            "SELECT transaction_id, account_id, timestamp, amount_cents, balance_before_cents, "
            "transaction_direction, transaction_status, transaction_type, channel, merchant_id, "
            "counterparty_id, device_id, location_state FROM transactions"
        ),
        "labels": (
            "SELECT transaction_id, label_role, is_confirmed_fraud, fraud_typology, "
            "suspicion_type FROM fraud_labels"
        ),
    }
    frames = {}
    with engine.connect() as connection:
        for name, query in queries.items():
            frames[name] = pd.read_sql(text(query), connection)
    engine.dispose()
    for column in ("timestamp", "opened_at", "enrolled_at", "first_seen_at", "event_at"):
        for frame in frames.values():
            if column in frame.columns:
                frame[column] = pd.to_datetime(frame[column])
    if frames["transactions"].empty:
        raise TrainingError("The book has no transactions to train on.")
    return frames


def _binary_frame(
    features: pd.DataFrame,
    labels: pd.DataFrame,
    transactions: pd.DataFrame,
) -> pd.DataFrame:
    merged = features.merge(
        labels[["transaction_id", "label_role", "is_confirmed_fraud"]],
        on="transaction_id",
        how="inner",
        validate="one_to_one",
    )
    merged = merged.merge(
        transactions[["transaction_id", "timestamp"]],
        on="transaction_id",
        how="left",
        validate="one_to_one",
    )
    binary = merged[merged["label_role"].isin([LABEL_LEGITIMATE, LABEL_CONFIRMED])].copy()
    if binary.empty or binary["is_confirmed_fraud"].nunique() < 2:
        raise TrainingError("The binary population needs legitimate and confirmed-fraud rows.")
    return binary


def _evaluate_partition(
    binary: pd.DataFrame,
    confirmed_features: pd.DataFrame,
    partition: Partition,
    seed: int,
    n_estimators: int,
    model_dir: Path | None,
) -> dict[str, object]:
    if partition.overlap_count() != 0:
        raise TrainingError(f"{partition.name} folds overlap.")
    labeled = binary.set_index("transaction_id")
    before = {
        name: _fit_model(
            name,
            *_slice(labeled, partition.train_ids),
            *_slice(labeled, partition.validation_ids),
            *_slice(labeled, partition.test_ids),
            seed,
            n_estimators,
            model_dir,
            augmented=False,
        )
        for name in MODEL_NAMES
    }
    x_train, y_train, _amounts, _ids = _slice(labeled, partition.train_ids)
    extra_columns = list(MODEL_NUMERIC) + list(MODEL_CATEGORICAL)
    extra = confirmed_features.loc[:, extra_columns].reset_index(drop=True)
    extra_y = np.ones(len(extra), dtype=int)
    x_aug = pd.concat([x_train, extra], ignore_index=True)
    y_aug = np.concatenate([y_train, extra_y])
    after = {
        name: _fit_model(
            name,
            x_aug,
            y_aug,
            np.zeros(len(x_aug), dtype=np.int64),
            np.arange(len(x_aug)),
            *_slice(labeled, partition.validation_ids),
            *_slice(labeled, partition.test_ids),
            seed,
            n_estimators,
            model_dir,
            augmented=True,
        )
        for name in MODEL_NAMES
    }
    counts = {
        fold: _count_fold(labeled, getattr(partition, f"{fold}_ids"))
        for fold in ("train", "validation", "test")
    }
    return {
        "counts": counts,
        "before_augmentation": before,
        "after_augmentation": after,
        "augmented_training_rows": int(len(x_aug)),
        "test_rows_identical_before_and_after": _same_test_rows(before, after),
    }


def _fit_model(
    name: str,
    x_train: pd.DataFrame,
    y_train: np.ndarray,
    train_amounts: np.ndarray,
    train_ids: np.ndarray,
    x_val: pd.DataFrame,
    y_val: np.ndarray,
    val_amounts: np.ndarray,
    val_ids: np.ndarray,
    x_test: pd.DataFrame,
    y_test: np.ndarray,
    test_amounts: np.ndarray,
    test_ids: np.ndarray,
    seed: int,
    n_estimators: int,
    model_dir: Path | None,
    augmented: bool,
) -> dict[str, object]:
    del train_amounts, train_ids
    if np.unique(y_train).size < 2 and name != "majority_class":
        return {
            "status": "skipped",
            "reason": "training fold has one class",
            "score_kind": SCORE_KIND[name],
        }
    pipeline = _fit_pipeline(name, x_train, y_train, seed, n_estimators)
    val_scores = _score(name, pipeline, x_val)
    test_scores = _score(name, pipeline, x_test)
    threshold = choose_threshold(y_val, val_scores)
    result: dict[str, object] = {
        "status": "fit",
        "score_kind": SCORE_KIND[name],
        "threshold": threshold,
        "threshold_selected_on": "validation",
        "validation": evaluate_scores(y_val, val_scores, val_amounts, threshold, val_ids),
        "test": evaluate_scores(y_test, test_scores, test_amounts, threshold, test_ids),
    }
    if name == "logistic_regression":
        scaler = pipeline.named_steps["prep"].named_transformers_["num"]
        amount_index = list(MODEL_NUMERIC).index("amount_cents")
        result["amount_cents_scaler_mean"] = round(float(scaler.mean_[amount_index]), 6)
        result["amount_cents_training_mean"] = round(float(x_train["amount_cents"].mean()), 6)
    if model_dir is not None and pipeline is not None and name != "majority_class":
        folder = model_dir / ("after" if augmented else "before")
        folder.mkdir(parents=True, exist_ok=True)
        joblib.dump(pipeline, folder / f"{name}.joblib")
    return result


def _fit_pipeline(
    name: str,
    x_train: pd.DataFrame,
    y_train: np.ndarray,
    seed: int,
    n_estimators: int,
) -> Pipeline | None:
    if name == "majority_class":
        return None
    if name == "logistic_regression":
        estimator = LogisticRegression(
            max_iter=1_000,
            class_weight="balanced",
            random_state=seed,
        )
        pipeline = Pipeline([("prep", _preprocessor()), ("model", estimator)])
        pipeline.fit(x_train, y_train)
        return pipeline
    if name == "random_forest":
        estimator = RandomForestClassifier(
            n_estimators=n_estimators,
            max_depth=12,
            min_samples_leaf=5,
            class_weight="balanced_subsample",
            random_state=seed,
            n_jobs=1,
        )
        pipeline = Pipeline([("prep", _preprocessor()), ("model", estimator)])
        pipeline.fit(x_train, y_train)
        return pipeline
    if name == "isolation_forest":
        contamination = min(0.5, max(float(np.mean(y_train)), 0.001))
        estimator = IsolationForest(
            n_estimators=n_estimators,
            contamination=contamination,
            random_state=seed,
            n_jobs=1,
        )
        pipeline = Pipeline([("prep", _preprocessor()), ("model", estimator)])
        pipeline.fit(x_train)
        return pipeline
    raise TrainingError(f"Unknown model '{name}'.")


def _score(name: str, pipeline: Pipeline | None, features: pd.DataFrame) -> np.ndarray:
    if name == "majority_class":
        return np.zeros(len(features), dtype=float)
    if pipeline is None:
        raise TrainingError(f"{name} was not fit.")
    if name == "isolation_forest":
        return -pipeline.decision_function(features)
    return pipeline.predict_proba(features)[:, 1]


def _slice(
    labeled: pd.DataFrame,
    ids: tuple[int, ...],
) -> tuple[pd.DataFrame, np.ndarray, np.ndarray, np.ndarray]:
    ordered = labeled.loc[list(ids)]
    columns = list(MODEL_NUMERIC) + list(MODEL_CATEGORICAL)
    features = ordered.loc[:, columns].reset_index(drop=True)
    labels = ordered["is_confirmed_fraud"].to_numpy(dtype=int)
    amounts = ordered["amount_cents"].to_numpy(dtype=np.int64)
    id_array = np.asarray(list(ids), dtype=np.int64)
    return features, labels, amounts, id_array


def _count_fold(labeled: pd.DataFrame, ids: tuple[int, ...]) -> dict[str, int]:
    labels = labeled.loc[list(ids), "is_confirmed_fraud"].to_numpy(dtype=int)
    confirmed = int(labels.sum())
    return {
        "rows": int(len(ids)),
        "confirmed_fraud": confirmed,
        "legitimate": int(len(ids) - confirmed),
    }


def _same_test_rows(
    before: dict[str, dict[str, object]], after: dict[str, dict[str, object]]
) -> bool:
    """Return whether validation and test kept the same rows after augmentation.

    Positives come from the labels, so a matching positive count plus a matching
    row count means the evaluated ids did not change. Scores are allowed to change.
    """
    for split in ("validation", "test"):
        before_metrics = before["majority_class"][split]
        after_metrics = after["majority_class"][split]
        if int(before_metrics["rows"]) != int(after_metrics["rows"]):  # type: ignore[index]
            return False
        if int(before_metrics["positives"]) != int(after_metrics["positives"]):  # type: ignore[index]
            return False
    return True


def _preprocessor() -> ColumnTransformer:
    return ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), list(MODEL_NUMERIC)),
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                list(MODEL_CATEGORICAL),
            ),
        ]
    )


def _replace_training_records(database_path: Path, records: pd.DataFrame) -> None:
    engine = make_engine(database_path)
    with engine.begin() as connection:
        connection.execute(delete(SyntheticTrainingRecord))
        insert_frame(connection, SyntheticTrainingRecord.__table__, records)
    engine.dispose()


def main(argv: list[str] | None = None) -> None:
    """CLI entry point for ``python -m sentinel.ml.train``."""
    parser = argparse.ArgumentParser(description="Train the Sentinel Phase 3 comparison.")
    parser.add_argument("--profile", default=None, help="Profile name in config/settings.yaml.")
    parser.add_argument("--config", type=Path, default=None, help="Alternate settings file.")
    parser.add_argument("--n-estimators", type=int, default=100, help="Trees for forest models.")
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Directory for metrics.json. Defaults to reports/model.",
    )
    args = parser.parse_args(argv)
    if args.n_estimators < 1:
        raise TrainingError("--n-estimators must be positive.")
    settings = load_settings(args.config, profile=args.profile)
    output = args.output or (settings.project_root / "reports" / "model")
    resolved = output.resolve()
    root = settings.project_root.resolve()
    if resolved != root and root not in resolved.parents:
        raise ConfigError(f"Output directory escapes the project root: {output}")
    run_training(settings, resolved, n_estimators=args.n_estimators, save_models=True)


if __name__ == "__main__":
    main()
