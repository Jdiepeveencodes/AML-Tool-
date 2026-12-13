"""Training experiment workspace.

Controls update a count preview. A model is fit only after Validate configuration
and Start training. The published operations model is not written.
"""

from __future__ import annotations

from dataclasses import replace

import pandas as pd
import streamlit as st
from lab_pages import _lab_root

from sentinel.config import find_project_root, load_settings
from sentinel.dashboard.experiment_charts import (
    confusion_figure,
    curve_figure,
    importance_figure,
    recall_comparison_figure,
)
from sentinel.data.dataset_manifest import read_manifest
from sentinel.demo import demo_mode_enabled
from sentinel.exceptions import TrainingError
from sentinel.ml.augmentation_plan import plan_additional_records, plan_target_prevalence
from sentinel.ml.experiments import (
    APPROVAL_STATUSES,
    CLASS_WEIGHTS,
    ExperimentRegistry,
    ExperimentRequest,
    cancel_experiment,
    comparisons_are_compatible,
    execute_experiment,
    experiment_id,
    score_frozen,
    validate_configuration,
    workload_for,
)
from sentinel.ml.train import MODEL_NAMES

_MODEL_LABELS = {
    "majority_class": "Majority class",
    "logistic_regression": "Logistic regression",
    "random_forest": "Random forest",
    "isolation_forest": "Isolation forest",
}
_PARTITION_LABELS = {
    "stratified": "Stratified 80/20 development and test",
    "chronological": "Chronological future-transaction holdout",
    "customer_group": "Customer-group holdout",
}
_PRESETS = {
    "Original prevalence": ("additional", 0, 2.0, "none"),
    "Class-weighted training": ("additional", 0, 2.0, "balanced"),
    "Light synthetic augmentation": ("prevalence", 0, 2.0, "none"),
    "Moderate synthetic augmentation": ("prevalence", 0, 5.0, "none"),
    "Heavy synthetic augmentation": ("prevalence", 0, 10.0, "none"),
    "Target 20 percent": ("prevalence", 0, 20.0, "none"),
}
_METRIC_LABELS = (
    ("accuracy", "Accuracy"),
    ("precision", "Precision"),
    ("recall", "Recall"),
    ("f1", "F1 score"),
    ("average_precision", "Average precision"),
    ("roc_auc", "ROC-AUC"),
    ("false_positive_rate", "False positive rate"),
    ("false_negative_rate", "False negative rate"),
    ("alert_volume", "Alert volume"),
    ("alerts_per_thousand", "Alerts per 1,000 transactions"),
    ("prevalence", "Confirmed fraud prevalence"),
)


def render_experiment_page() -> None:
    """Show dataset controls, an explicit training action, and stored results."""
    st.title("Training Experiments")
    st.caption(
        "Experimental configurations are not recommended operating points. "
        "Suspicious-only rows are excluded from the binary matrix. "
        "There is no generative investigation assistant on this page."
    )
    st.info(
        "The operations console keeps the model in reports/model. "
        "Approval and rollback on this page change the experiment registry only."
    )
    lab_root = _lab_root()
    eligible, blocked = _dataset_choices(lab_root)
    _blocked_table(blocked)
    if eligible.empty:
        st.info("Generate a validated baseline dataset before configuring an experiment.")
        _registry_sections(lab_root)
        return
    request = _controls(eligible)
    _selected_dataset(lab_root, request)
    plan = _live_plan(lab_root, request)
    _actions(lab_root, request, plan)
    result = st.session_state.get("exp_result")
    if isinstance(result, dict) and result.get("run_status") == "COMPLETED":
        _result_panel(result)
    _registry_sections(lab_root)


def _controls(eligible: pd.DataFrame) -> ExperimentRequest:
    _ensure_defaults()
    labels = [_dataset_label(row) for _, row in eligible.iterrows()]
    ids = [str(row.dataset_id) for _, row in eligible.iterrows()]
    preferred = str(st.session_state.get("experiment_dataset_id", ""))
    stored_label = st.session_state.get("exp_dataset_label")
    if stored_label not in labels:
        index = ids.index(preferred) if preferred in ids else 0
        st.session_state["exp_dataset_label"] = labels[index]
    selected = st.selectbox("Baseline dataset", labels, key="exp_dataset_label")
    dataset_id = ids[labels.index(str(selected))]
    manifest = _manifest_for(dataset_id)
    st.selectbox(
        "Experiment preset",
        list(_PRESETS),
        key="exp_preset",
        on_change=_apply_preset,
        help="These presets are experimental settings, not a recommended model.",
    )
    st.caption("Choosing a preset does not train a model.")
    name = st.text_input("Experiment name", key="exp_name")
    if "exp_model_label" not in st.session_state:
        st.session_state["exp_model_label"] = _MODEL_LABELS["logistic_regression"]
    model_label = st.selectbox(
        "Model",
        [_MODEL_LABELS[item] for item in MODEL_NAMES],
        key="exp_model_label",
    )
    model = next(key for key, label in _MODEL_LABELS.items() if label == model_label)
    partition_label = st.selectbox(
        "Validation strategy",
        list(_PARTITION_LABELS.values()),
        key="exp_partition_label",
    )
    partition = next(key for key, label in _PARTITION_LABELS.items() if label == partition_label)
    st.caption(_partition_caption(partition))
    weight = st.selectbox(
        "Class weighting",
        list(CLASS_WEIGHTS),
        key="exp_class_weight",
        help="Balanced uses the verified weighting. Isolation Forest ignores it.",
    )
    seed = int(st.number_input("Random seed", min_value=0, max_value=2_147_483_647, key="exp_seed"))
    mode = st.radio(
        "Augmentation mode",
        ("additional", "prevalence"),
        format_func=lambda value: (
            "Additional confirmed fraud records"
            if value == "additional"
            else "Target training prevalence"
        ),
        key="exp_mode",
    )
    additional = _pair("Additional confirmed fraud records", "exp_additional", 0, 1750, 1, 0)
    prevalence = _pair("Target confirmed-fraud percent", "exp_prevalence", 0.1, 50.0, 0.1, 2.0)
    if mode == "additional":
        st.caption("The prevalence field is unused in additional-record mode.")
    else:
        st.caption("The additional-record field is unused in target-prevalence mode.")
    trees = _pair("Trees", "exp_trees", 10, 200, 10, 30)
    if model in {"logistic_regression", "majority_class"}:
        st.caption("Tree count is stored and ignored for this model.")
    if model == "isolation_forest":
        st.caption(
            "Isolation Forest trains on the eligible rows. "
            "Contamination follows the training fraud share, bounded from 0.1% to 50%. "
            "Its score is an anomaly score, not a probability."
        )
    authorize = st.checkbox(
        "Authorize one final test evaluation",
        key="exp_authorize",
        help="The test fold is scored once. It is not used to choose the threshold.",
    )
    influenced = st.checkbox(
        "A prior final test influenced this configuration",
        key="exp_influenced",
        help="Records that the evaluation process is contaminated.",
    )
    if influenced:
        st.warning(
            "This experiment will be marked contaminated. "
            "Establish a new independent holdout before treating a final test as clean."
        )
    unused_target = 0.0 if mode == "additional" else float(prevalence)
    unused_additional = 0 if mode == "prevalence" else int(additional)
    return ExperimentRequest(
        name=name or "Baseline experiment",
        dataset_id=dataset_id,
        dataset_purpose=str(manifest.purpose),
        dataset_fingerprint=str(manifest.fingerprints.get("sentinel.db", "")),
        generator_version=manifest.generator_version,
        partition=partition,
        model=model,
        seed=seed,
        class_weight=str(weight),
        n_estimators=int(trees),
        mode=str(mode),
        additional_fraud=unused_additional,
        target_percent=unused_target,
        authorize_final_test=bool(authorize),
        influenced_by_prior_final_test=bool(influenced),
    )


def _live_plan(lab_root, request: ExperimentRequest):
    database = lab_root / request.dataset_id / "sentinel.db"
    cache_key = (request.dataset_id, request.partition, request.seed)
    cache = st.session_state.get("exp_fold_cache")
    if not isinstance(cache, dict) or cache.get("key") != cache_key:
        counted_request = replace(
            request, mode="additional", additional_fraud=0, target_percent=0.0
        )
        try:
            with st.spinner("Counting the training fold. This does not fit a model."):
                counted = validate_configuration(counted_request, database)
        except TrainingError as exc:
            st.error(str(exc))
            return None
        cache = {
            "key": cache_key,
            "train_rows": int(counted["train_rows"]),
            "train_fraud": int(counted["train_fraud"]),
            "validation_rows": int(counted["validation_rows"]),
            "test_rows": int(counted["test_rows"]),
            "suspected": int(counted["suspected_rows_excluded"]),
        }
        st.session_state["exp_fold_cache"] = cache
    try:
        if request.mode == "additional":
            plan = plan_additional_records(
                int(cache["train_rows"]), int(cache["train_fraud"]), request.additional_fraud
            )
        else:
            plan = plan_target_prevalence(
                int(cache["train_rows"]), int(cache["train_fraud"]), request.target_percent
            )
    except TrainingError as exc:
        st.warning(str(exc))
        return None
    st.subheader("Training class distribution")
    st.dataframe(
        pd.DataFrame(
            [
                {"quantity": "Eligible training rows", "value": plan.existing_rows},
                {"quantity": "Confirmed fraud already in training", "value": plan.existing_fraud},
                {"quantity": "Existing prevalence", "value": plan.existing_prevalence},
                {"quantity": "Additional confirmed fraud rows", "value": plan.additional_fraud},
                {"quantity": "Resulting training rows", "value": plan.resulting_rows},
                {"quantity": "Resulting confirmed fraud", "value": plan.resulting_fraud},
                {"quantity": "Resulting prevalence", "value": plan.resulting_prevalence},
                {"quantity": "Validation rows, threshold only", "value": cache["validation_rows"]},
                {"quantity": "Held-out test rows", "value": cache["test_rows"]},
                {"quantity": "Suspicious-only rows excluded", "value": cache["suspected"]},
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    st.caption(plan.note)
    st.caption(
        "Prevalence rounding uses the smallest whole number of extra confirmed rows "
        "that meets the target. Records are not removed when the target is lower."
    )
    return plan


def _actions(lab_root, request: ExperimentRequest, plan: object) -> None:
    identifier = experiment_id(request)
    columns = st.columns(3)
    with columns[0]:
        if st.button("Validate configuration", disabled=plan is None):
            st.session_state["exp_validated_id"] = identifier
            st.session_state["exp_status"] = "VALIDATED"
            st.success("Configuration validated. Training has not started.")
    locked = st.session_state.get("exp_validated_id") == identifier and plan is not None
    with columns[1]:
        if st.button("Start training", disabled=not locked):
            _train(lab_root, request)
    with columns[2]:
        if st.button("Cancel configuration", disabled=not locked):
            cancel_experiment(request, lab_root / "experiments", find_project_root())
            st.session_state["exp_validated_id"] = None
            st.session_state["exp_status"] = "CANCELLED"
            st.info("Configuration cancelled before training. No model was fit.")
    if plan is not None and not locked:
        st.caption(
            "Validate this configuration before training. Slider changes do not fit a model."
        )
    elif locked:
        st.caption(
            "Evaluation choices are locked to this validated configuration. "
            "Change a control and the run must be validated again."
        )


def _train(lab_root, request: ExperimentRequest) -> None:
    database = lab_root / request.dataset_id / "sentinel.db"
    manifest = _manifest_for(request.dataset_id)
    settings = load_settings(profile="baseline" if demo_mode_enabled() else None)
    st.session_state["exp_status"] = "TRAINING"
    try:
        with st.spinner("Training on the validated configuration."):
            record = execute_experiment(
                request,
                database,
                lab_root / "experiments",
                find_project_root(),
                settings.simulation_end,
                manifest,
            )
    except TrainingError as exc:
        st.session_state["exp_status"] = "FAILED"
        st.error(str(exc))
        return
    st.session_state["exp_result"] = record
    st.session_state["exp_status"] = record["run_status"]
    st.success(
        f"Experiment {record['experiment_id']} is {record['run_status']}. "
        "It was not installed as the operations model."
    )


def _result_panel(record: dict[str, object]) -> None:
    st.subheader("Experiment result")
    st.caption(
        f"Evaluation dataset {record['dataset_id']}, validation fold. "
        f"Fingerprint {record['dataset_fingerprint']}."
    )
    identity = pd.DataFrame(
        [
            {"field": "Experiment", "value": record["experiment_id"]},
            {"field": "Run status", "value": " → ".join(
                str(item["state"]) for item in record["state_log"]  # type: ignore[index]
            )},
            {"field": "Model", "value": record["model"]},
            {"field": "Score", "value": record["score_note"]},
            {"field": "Training rows", "value": record["training_rows"]},
            {"field": "Training fraud prevalence", "value": record["training_prevalence"]},
            {"field": "Augmentation rows", "value": record["augmentation"]["additional_fraud"]},  # type: ignore[index]
            {"field": "Threshold", "value": record["threshold"]},
            {"field": "Threshold source", "value": record["threshold_selected_on"]},
            {"field": "Training seconds", "value": record["training_seconds"]},
            {"field": "Artifact bytes", "value": record["model_artifact_bytes"]},
            {"field": "Artifact fingerprint", "value": record["model_artifact_fingerprint"]},
            {"field": "Generator", "value": record["generator_version"]},
            {"field": "Source revision", "value": record["source_code_version"]},
            {"field": "Approval", "value": record["approval_status"]},
        ]
    )
    st.dataframe(identity, hide_index=True, width="stretch")
    _metrics_block(record["validation"], "Validation metrics")  # type: ignore[arg-type]
    if record.get("final_test"):
        _metrics_block(record["final_test"], "Authorized final test")  # type: ignore[arg-type]
    else:
        st.info(str(record["final_test_note"]))
    matrix = record["validation"]["confusion_matrix"]  # type: ignore[index]
    st.plotly_chart(confusion_figure(matrix), width="stretch")
    curves = record["validation_curves"]
    st.plotly_chart(
        curve_figure(
            curves["precision_recall"],  # type: ignore[index]
            "Validation precision-recall curve",
            "Recall",
            "Precision",
        ),
        width="stretch",
    )
    st.plotly_chart(
        curve_figure(
            curves["roc"],  # type: ignore[index]
            "Validation ROC curve",
            "False positive rate",
            "True positive rate",
        ),
        width="stretch",
    )
    st.caption(str(curves["note"]))  # type: ignore[index]
    importance = record["feature_importance"]
    if importance:
        st.plotly_chart(importance_figure(importance), width="stretch")  # type: ignore[arg-type]
    else:
        st.caption("This model does not produce coefficient or impurity importance.")
    calibration = record["calibration"]
    st.caption(str(calibration["note"]))  # type: ignore[index]
    if calibration["bins"]:  # type: ignore[index]
        st.dataframe(pd.DataFrame(calibration["bins"]), hide_index=True, width="stretch")  # type: ignore[index]
    _workload_block(record, final=False)
    for item in record["known_limitations"]:  # type: ignore[union-attr]
        st.caption(str(item))


def _metrics_block(metrics: dict[str, object], title: str) -> None:
    st.subheader(title)
    rows = [{"metric": label, "value": metrics.get(key)} for key, label in _METRIC_LABELS]
    matrix = metrics["confusion_matrix"]
    if isinstance(matrix, dict):
        rows.extend(
            {"metric": key.replace("_", " ").capitalize(), "value": value}
            for key, value in matrix.items()
        )
    precision_at_k = metrics.get("precision_at_k") or {}
    recall_at_k = metrics.get("recall_at_k") or {}
    if isinstance(precision_at_k, dict):
        rows.append({"metric": "Precision at K", "value": precision_at_k.get("precision")})
    if isinstance(recall_at_k, dict):
        rows.append({"metric": "Recall at K", "value": recall_at_k.get("recall")})
    rows.append(
        {
            "metric": "Confirmed fraud value identified (cents)",
            "value": metrics.get("confirmed_fraud_value_cents"),
        }
    )
    rows.append(
        {
            "metric": "Confirmed fraud value missed (cents)",
            "value": metrics.get("missed_fraud_value_cents"),
        }
    )
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    for note in metrics.get("undefined_metrics", []):  # type: ignore[union-attr]
        st.caption(str(note))
    st.caption(
        f"Confirmed fraud prevalence in this population: {metrics.get('prevalence')}. "
        f"Evaluation rows: {metrics.get('rows')}."
    )


def _workload_block(record: dict[str, object], *, final: bool) -> None:
    minutes = _pair("Estimated review minutes per alert", "exp_review", 1, 60, 1, 8)
    try:
        workload = workload_for(record, float(minutes), final=final)
    except TrainingError as exc:
        st.warning(str(exc))
        return
    st.subheader("Investigative workload")
    st.caption(str(workload["estimate_label"]))
    st.caption(str(workload["value_label"]))
    rows = [
        {"measure": "Total alerts", "value": workload["total_alerts"]},
        {
            "measure": "Confirmed simulated fraud among alerts",
            "value": workload["confirmed_simulated_fraud_among_alerts"],
        },
        {
            "measure": "Legitimate transactions among alerts",
            "value": workload["legitimate_transactions_among_alerts"],
        },
        {
            "measure": "Investigations per detected fraudulent transaction",
            "value": workload["investigations_per_detected_fraudulent_transaction"],
        },
        {"measure": "Fraud recall", "value": workload["fraud_recall"]},
        {"measure": "Estimated review minutes", "value": workload["estimated_review_minutes"]},
        {
            "measure": "Flagged transaction value (cents)",
            "value": workload["flagged_transaction_value_cents"],
        },
        {
            "measure": "Confirmed fraudulent value identified (cents)",
            "value": workload["confirmed_fraud_value_identified_cents"],
        },
        {
            "measure": "Confirmed fraudulent value missed (cents)",
            "value": workload["confirmed_fraud_value_missed_cents"],
        },
    ]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def _registry_sections(lab_root) -> None:
    registry = ExperimentRegistry(lab_root / "experiments")
    entries = [
        value for value in registry.entries().values() if value.get("run_status") == "COMPLETED"
    ]
    st.subheader("Completed experiments")
    if not entries:
        st.info("No completed experiment is registered in this session.")
        return
    summary = pd.DataFrame([_summary_row(entry) for entry in entries])
    st.dataframe(summary, hide_index=True, width="stretch")
    labels = [f"{entry['experiment_id']} · {entry['name']}" for entry in entries]
    left, right = st.columns(2)
    with left:
        first = st.selectbox("Compare", labels, key="exp_compare_left")
    with right:
        second = st.selectbox(
            "With",
            labels,
            index=min(1, len(labels) - 1),
            key="exp_compare_right",
        )
    _compare(entries, labels, str(first), str(second))
    _approval(registry, entries, labels)
    _frozen(lab_root, registry, entries, labels)


def _compare(
    entries: list[dict[str, object]],
    labels: list[str],
    first: str,
    second: str,
) -> None:
    left = entries[labels.index(first)]
    right = entries[labels.index(second)]
    compatible, reason = comparisons_are_compatible(left, right)
    if compatible:
        st.success(reason)
    else:
        st.warning(reason)
    rows = [_summary_row(left), _summary_row(right)]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    if not compatible or left["experiment_id"] == right["experiment_id"]:
        return
    chart_rows = []
    for entry in (left, right):
        validation = entry["validation"]
        chart_rows.append(
            {
                "name": entry["name"],
                "false_positive_rate": validation["false_positive_rate"],  # type: ignore[index]
                "recall": validation["recall"],  # type: ignore[index]
            }
        )
    st.plotly_chart(recall_comparison_figure(chart_rows), width="stretch")


def _approval(
    registry: ExperimentRegistry,
    entries: list[dict[str, object]],
    labels: list[str],
) -> None:
    st.subheader("Model registry")
    st.caption("Changing approval does not copy a file into the operations model.")
    selected = st.selectbox("Registry experiment", labels, key="exp_approval_target")
    entry = entries[labels.index(str(selected))]
    status = st.selectbox("Approval status", list(APPROVAL_STATUSES), key="exp_approval_status")
    columns = st.columns(2)
    with columns[0]:
        if st.button("Set approval"):
            try:
                updated = registry.set_approval(str(entry["experiment_id"]), str(status))
            except TrainingError as exc:
                st.error(str(exc))
            else:
                st.success(
                    f"Approval is {updated['approval_status']}. "
                    "The operations model was not changed."
                )
    with columns[1]:
        if st.button("Roll back demo approval"):
            try:
                restored = registry.rollback()
            except TrainingError as exc:
                st.error(str(exc))
            else:
                st.success(f"Restored experiment {restored}. The operations model was not changed.")


def _frozen(lab_root, registry: ExperimentRegistry, entries, labels) -> None:
    del registry
    st.subheader("Frozen evaluation")
    st.caption(
        "Stress, drift, locked, and independent books are scored with the saved model. "
        "The threshold is not retuned. An independent synthetic holdout does not establish "
        "real-world banking effectiveness."
    )
    books = _frozen_books(lab_root)
    if not books:
        st.info("No validated stress, drift, locked, or independent dataset is in this session.")
        return
    model_label = st.selectbox("Completed model", labels, key="exp_frozen_model")
    book_labels = list(books)
    book_label = st.selectbox("Evaluation dataset", book_labels, key="exp_frozen_dataset")
    authorized = st.checkbox("Authorize this frozen evaluation", key="exp_frozen_authorized")
    if st.button("Score frozen model"):
        entry = entries[labels.index(str(model_label))]
        book = books[str(book_label)]
        try:
            measured = score_frozen(
                str(entry["experiment_id"]),
                lab_root / "experiments",
                lab_root / book["dataset_id"] / "sentinel.db",
                dataset_id=book["dataset_id"],
                dataset_purpose=book["purpose"],
                dataset_fingerprint=book["fingerprint"],
                authorized=bool(authorized),
            )
        except TrainingError as exc:
            st.error(str(exc))
            return
        st.success(str(measured["note"]))
        _metrics_block(measured, "Frozen evaluation")


def _summary_row(entry: dict[str, object]) -> dict[str, object]:
    validation = entry.get("validation") or {}
    augmentation = entry.get("augmentation") or {}
    final_test = entry.get("final_test") or {}
    return {
        "experiment": entry.get("experiment_id"),
        "name": entry.get("name"),
        "training dataset": entry.get("dataset_id"),
        "fingerprint": entry.get("dataset_fingerprint"),
        "partition": entry.get("partition"),
        "training rows": entry.get("training_rows"),
        "training prevalence": entry.get("training_prevalence"),
        "augmentation rows": (
            augmentation.get("additional_fraud") if isinstance(augmentation, dict) else None
        ),
        "model": entry.get("model"),
        "threshold": entry.get("threshold"),
        "validation recall": validation.get("recall") if isinstance(validation, dict) else None,
        "validation precision": (
            validation.get("precision") if isinstance(validation, dict) else None
        ),
        "final test recall": final_test.get("recall") if isinstance(final_test, dict) else None,
        "training seconds": entry.get("training_seconds"),
        "artifact bytes": entry.get("model_artifact_bytes"),
        "approval": entry.get("approval_status"),
    }


def _dataset_choices(lab_root):
    from sentinel.dashboard.lab_measure import registry_table

    frame = registry_table(lab_root)
    if frame.empty:
        return frame, frame
    eligible_rows = []
    blocked_rows = []
    for _, row in frame.iterrows():
        reason = _block_reason(row)
        if reason:
            blocked_rows.append({**row.to_dict(), "reason": reason})
        else:
            eligible_rows.append(row.to_dict())
    eligible = pd.DataFrame(eligible_rows) if eligible_rows else frame.iloc[0:0]
    blocked = pd.DataFrame(blocked_rows) if blocked_rows else frame.iloc[0:0]
    return eligible, blocked


def _block_reason(row: pd.Series) -> str:
    purpose = str(row.get("purpose", ""))
    status = str(row.get("validation_status", ""))
    outcome = str(row.get("validation_outcome", ""))
    if purpose != "BASELINE":
        return f"{purpose} cannot be a training source."
    if status != "VALIDATED" or outcome not in {"PASS", "PASS WITH WARNINGS"}:
        return "Validation did not pass, so the dataset cannot be used for training."
    return ""


def _blocked_table(blocked: pd.DataFrame) -> None:
    if blocked.empty:
        return
    st.caption("These datasets stay out of training.")
    columns = [
        column
        for column in ("dataset_id", "purpose", "validation_status", "fingerprint", "reason")
        if column in blocked.columns
    ]
    st.dataframe(blocked.loc[:, columns], hide_index=True, width="stretch")


def _selected_dataset(lab_root, request: ExperimentRequest) -> None:
    del lab_root
    st.subheader("Selected dataset")
    st.dataframe(
        pd.DataFrame(
            [
                {"field": "Dataset id", "value": request.dataset_id},
                {"field": "Purpose", "value": request.dataset_purpose},
                {"field": "Fingerprint", "value": request.dataset_fingerprint},
                {"field": "Generator", "value": request.generator_version},
                {
                    "field": "Evaluation population",
                    "value": "Validation fold of this dataset. Test fold only if authorized.",
                },
            ]
        ),
        hide_index=True,
        width="stretch",
    )


def _frozen_books(lab_root) -> dict[str, dict[str, str]]:
    from sentinel.dashboard.lab_measure import registry_table

    frame = registry_table(lab_root)
    allowed = {"STRESS_TEST", "DRIFT_TEST", "LOCKED_TEST", "INDEPENDENT_HOLDOUT"}
    books = {}
    if frame.empty:
        return books
    for _, row in frame.iterrows():
        if str(row.get("purpose")) not in allowed:
            continue
        if str(row.get("validation_status")) != "VALIDATED":
            continue
        dataset_id = str(row["dataset_id"])
        manifest = read_manifest(lab_root / dataset_id / "manifest.json")
        label = f"{dataset_id} · {row.get('purpose')}"
        books[label] = {
            "dataset_id": dataset_id,
            "purpose": str(row.get("purpose")),
            "fingerprint": str(manifest.fingerprints.get("sentinel.db", "")),
        }
    return books


def _manifest_for(dataset_id: str):
    path = _lab_root() / dataset_id / "manifest.json"
    return read_manifest(path)


def _dataset_label(row: pd.Series) -> str:
    return f"{row['dataset_id']} · {row['name']}"


def _partition_caption(partition: str) -> str:
    notes = {
        "stratified": (
            "Eighty percent development and twenty percent test. "
            "Validation is twenty-five percent of development, stratified on confirmed fraud."
        ),
        "chronological": (
            "Earliest rows train. Later rows select the threshold and then the holdout."
        ),
        "customer_group": (
            "Every row for a customer stays in one fold. The fraud rate is not forced to match."
        ),
    }
    return notes[partition]


def _ensure_defaults() -> None:
    defaults = {
        "exp_name": "Baseline experiment",
        "exp_preset": "Original prevalence",
        "exp_class_weight": "none",
        "exp_seed": 42,
        "exp_mode": "additional",
        "exp_partition_label": _PARTITION_LABELS["stratified"],
        "exp_authorize": False,
        "exp_influenced": False,
        "exp_additional_slider": 0,
        "exp_additional_number": 0,
        "exp_prevalence_slider": 2.0,
        "exp_prevalence_number": 2.0,
        "exp_trees_slider": 30,
        "exp_trees_number": 30,
        "exp_review_slider": 8,
        "exp_review_number": 8,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _apply_preset() -> None:
    mode, additional, target, weight = _PRESETS[str(st.session_state["exp_preset"])]
    st.session_state["exp_mode"] = mode
    st.session_state["exp_class_weight"] = weight
    st.session_state["exp_additional_slider"] = additional
    st.session_state["exp_additional_number"] = additional
    st.session_state["exp_prevalence_slider"] = target
    st.session_state["exp_prevalence_number"] = target
    st.session_state["exp_validated_id"] = None


def _pair(
    label: str,
    key: str,
    minimum: float,
    maximum: float,
    step: float,
    default: float,
) -> float:
    slider_key = f"{key}_slider"
    number_key = f"{key}_number"
    if slider_key not in st.session_state:
        st.session_state[slider_key] = default
    if number_key not in st.session_state:
        st.session_state[number_key] = default
    left, right = st.columns(2)
    with left:
        st.slider(
            label,
            min_value=minimum,
            max_value=maximum,
            step=step,
            key=slider_key,
            on_change=_copy_control,
            args=(slider_key, number_key),
        )
    with right:
        st.number_input(
            f"{label} value",
            min_value=minimum,
            max_value=maximum,
            step=step,
            key=number_key,
            on_change=_copy_control,
            args=(number_key, slider_key),
        )
    return float(st.session_state[number_key])


def _copy_control(source: str, target: str) -> None:
    value = st.session_state.get(source)
    current = st.session_state.get(target)
    if current is None or float(current) != float(value):
        st.session_state[target] = value
