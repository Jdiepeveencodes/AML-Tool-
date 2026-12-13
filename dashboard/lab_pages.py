"""Synthetic Data Laboratory and dataset registry pages.

Controls call the existing generator. Moving a slider updates the projected
counts only. A dataset is written when the user chooses Generate.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from sentinel.config import find_project_root, load_settings
from sentinel.dashboard.charts import daily_activity_figure
from sentinel.dashboard.lab_charts import (
    amount_figure,
    channel_count_figure,
    class_mix_figure,
    comparison_figure,
    customer_activity_figure,
    missingness_figure,
    overlap_figure,
    suspicion_count_figure,
    typology_count_figure,
)
from sentinel.dashboard.lab_config import (
    CLASS_EXPLANATION,
    DEMO_CUSTOMER_CAP,
    DEMO_TRANSACTION_CAP,
    FRAUD_NUMBER_STEP,
    FRAUD_SLIDER_STEP,
    GENERATOR_VERSION,
    HOST_LIMIT_NOTE,
    MAX_ADDITIONAL_TRAINING_RECORDS,
    MAX_CLASS_PERCENT,
    MAX_CUSTOMERS,
    MAX_PERIOD_DAYS,
    MAX_TRANSACTIONS,
    MIN_CUSTOMERS,
    MIN_PERIOD_DAYS,
    MIN_TRANSACTIONS,
    PRESET_NOTE,
    PRESETS,
    SELECTABLE_PURPOSES,
    SUSPICION_LABELS,
    SUSPICION_ORDER,
    TYPOLOGY_LABELS,
    TYPOLOGY_ORDER,
    DistributionPanel,
    LabForm,
    LabPreview,
    apply_preset,
    build_preview,
    default_form,
    form_from_manifest,
    form_to_payload,
    lab_storage,
    load_json_config,
    new_seed,
    reset_distributions,
    run_generation,
    save_named_config,
    snap_control,
    stage_label,
    training_eligible,
    validation_outcome,
)
from sentinel.dashboard.lab_measure import (
    DISCLAIMER,
    comparison_rows,
    data_dictionary_text,
    filter_registry,
    measured_dataset,
    registry_table,
    safe_dataset_file,
)
from sentinel.data.dataset_manifest import read_manifest
from sentinel.data.dataset_registry import LOCKED_PURPOSES, DatasetRegistry
from sentinel.demo import demo_mode_enabled
from sentinel.exceptions import ConfigError, DataValidationError, GenerationError

_INTEGRITY_LABELS = (
    ("total_records", "Total records generated"),
    ("unique_customers", "Unique customers"),
    ("unique_accounts", "Unique accounts"),
    ("confirmed_fraud", "Actual confirmed fraud"),
    ("suspicious_only", "Actual suspicious-only activity"),
    ("legitimate", "Actual legitimate transactions"),
    ("primary_key_violations", "Primary key violations"),
    ("foreign_key_violations", "Foreign key violations"),
    ("duplicate_records", "Duplicate records"),
    ("balance_reconciliation_errors", "Balance reconciliation errors"),
    ("invalid_timestamps", "Invalid timestamps"),
    ("missing_optional_fields", "Missing optional fields"),
    ("label_inconsistencies", "Label inconsistencies"),
    ("statistical_warnings", "Statistical integrity warnings"),
)


def render_lab_page() -> None:
    """Render configuration, projection, generation, and the latest measured result."""
    _ensure_state()
    demo = demo_mode_enabled()
    st.title("Synthetic Data Laboratory")
    st.caption(DISCLAIMER)
    st.caption(HOST_LIMIT_NOTE)
    _active_dataset_note()
    if st.session_state.get("lab_import_warning"):
        st.warning(str(st.session_state["lab_import_warning"]))
    _apply_pending_actions()
    epoch = int(st.session_state["lab_epoch"])
    form = st.session_state["lab_form"]
    _hydrate(form, epoch)
    _render_presets(epoch)
    _render_identity(epoch)
    _render_size_controls(epoch)
    _render_prevalence(epoch)
    _render_distribution(
        "Confirmed fraud typologies",
        "fraud",
        TYPOLOGY_ORDER,
        TYPOLOGY_LABELS,
        epoch,
        (
            "Manual mode keeps the percentages you enter and generates only when they total 100%. "
            "Normalized weight mode converts weights to percentages and shows those percentages "
            "before generation. A disabled category stays at 0%."
        ),
    )
    _render_distribution(
        "Unresolved suspicious activity",
        "suspicion",
        SUSPICION_ORDER,
        SUSPICION_LABELS,
        epoch,
        CLASS_EXPLANATION
        + " These categories are not confirmed transactional fraud.",
    )
    form = _read_form(epoch)
    st.session_state["lab_form"] = form
    preview = build_preview(form, demo=demo)
    _render_preview(form, preview)
    _render_generation(form, preview, demo)
    _render_measured_result()


def render_registry_page() -> None:
    """Search, inspect, export, and archive datasets for this session."""
    _ensure_state()
    st.title("Dataset Registry")
    st.caption(DISCLAIMER)
    st.caption(
        "Registry rows belong to this research session. "
        "The demonstration book is not listed here."
    )
    _active_dataset_note()
    lab_root = _lab_root()
    frame = registry_table(lab_root)
    if frame.empty:
        st.info(
            "No laboratory datasets are registered for this session. "
            "Generate one from Synthetic Data Laboratory. Existing investigations, "
            "case notes, and the demonstration book stay in place."
        )
        return
    filtered = _registry_filters(frame)
    st.dataframe(filtered, hide_index=True, width="stretch")
    labels = [_dataset_label(row) for _, row in filtered.iterrows()]
    if not labels:
        st.info("No datasets match this search.")
        return
    selected = st.selectbox("Dataset", options=labels)
    dataset_id = selected.split(" · ", 1)[0]
    _render_dataset_detail(lab_root, dataset_id)
    _render_comparison(lab_root)


def _ensure_state() -> None:
    if "lab_form" not in st.session_state:
        st.session_state["lab_form"] = default_form()
    if "lab_epoch" not in st.session_state:
        st.session_state["lab_epoch"] = 0
    if "lab_busy" not in st.session_state:
        st.session_state["lab_busy"] = False


def _apply_pending_actions() -> None:
    epoch = int(st.session_state["lab_epoch"])
    form = st.session_state["lab_form"]
    columns = st.columns(3)
    with columns[0]:
        choice = st.selectbox("Dataset preset", options=list(PRESETS), key="lab_preset_name")
    with columns[1]:
        if st.button("Apply preset", help="Updates the documented preset percentages."):
            st.session_state["lab_form"] = apply_preset(form, choice)
            st.session_state["lab_epoch"] = epoch + 1
            st.rerun()
    with columns[2]:
        if st.button("Reset typology percentages"):
            st.session_state["lab_form"] = reset_distributions(form)
            st.session_state["lab_epoch"] = epoch + 1
            st.rerun()
    st.caption(PRESET_NOTE)


def _render_presets(epoch: int) -> None:
    del epoch
    saved = _saved_configs()
    columns = st.columns(2)
    with columns[0]:
        upload = st.file_uploader(
            "Import configuration JSON",
            type=["json"],
            help="The file is validated before it replaces the form.",
        )
        if upload is not None:
            _import_upload(upload)
    with columns[1]:
        if saved:
            picked = st.selectbox("Saved configurations", options=saved)
            if st.button("Reload saved configuration"):
                _load_saved(picked)
        else:
            st.caption("Save a configuration after you set the controls. Nothing is saved yet.")


def _render_identity(epoch: int) -> None:
    st.subheader("Dataset configuration")
    st.text_input("Dataset name", key=f"name_{epoch}", max_chars=80)
    st.text_area("Dataset description", key=f"description_{epoch}", height=80)
    columns = st.columns(2)
    with columns[0]:
        st.selectbox("Dataset purpose", options=list(SELECTABLE_PURPOSES), key=f"purpose_{epoch}")
    with columns[1]:
        if st.button("Generate new seed"):
            st.session_state[f"seed_{epoch}"] = new_seed()
            st.rerun()
        st.number_input(
            "Random seed",
            min_value=0,
            max_value=2**31 - 1,
            step=1,
            key=f"seed_{epoch}",
            help="The same seed and configuration reproduce the same dataset id.",
        )
    st.caption(f"Generator version {GENERATOR_VERSION}.")
    if st.button("Save this configuration"):
        form = _read_form(epoch)
        path = save_named_config(_lab_root(), form)
        st.success(f"Saved configuration {path.name}.")


def _render_size_controls(epoch: int) -> None:
    st.caption(
        "Transaction and customer sliders stop at this generator's ceiling. "
        "The numeric fields accept the same range. "
        f"A demonstration session generates at most {DEMO_TRANSACTION_CAP:,} transactions "
        f"and {DEMO_CUSTOMER_CAP:,} customers."
    )
    _pair(
        "Total baseline transactions",
        identity="transactions",
        epoch=epoch,
        minimum=MIN_TRANSACTIONS,
        maximum=MAX_TRANSACTIONS,
        slider_step=1_000,
        number_step=10,
        slider_minimum=1_000,
        help_text=(
            "Baseline transactions, excluding additional training rows. "
            "The research brief suggested 10,000 to 1,000,000. This generator stops at 100,000."
        ),
    )
    _pair(
        "Customer count",
        identity="customers",
        epoch=epoch,
        minimum=MIN_CUSTOMERS,
        maximum=MAX_CUSTOMERS,
        slider_step=50,
        number_step=5,
        slider_minimum=50,
        help_text=(
            "Each account needs at least 8 legitimate transactions. "
            "The research brief suggested up to 50,000 customers. This generator stops at 5,000."
        ),
    )
    _pair(
        "Simulation duration (days)",
        identity="period",
        epoch=epoch,
        minimum=MIN_PERIOD_DAYS,
        maximum=MAX_PERIOD_DAYS,
        slider_step=1,
        number_step=1,
        help_text=(
            "The research brief suggested up to 365 days. This generator accepts 30 through 90."
        ),
    )


def _render_prevalence(epoch: int) -> None:
    st.caption(
        "Confirmed fraud and suspicious-only percentages are shares of baseline transactions."
    )
    _pair(
        "Confirmed fraud prevalence (%)",
        identity="fraud_rate",
        epoch=epoch,
        minimum=0,
        maximum=MAX_CLASS_PERCENT,
        slider_step=FRAUD_SLIDER_STEP,
        number_step=FRAUD_NUMBER_STEP,
        help_text="Slider step is 0.1 percentage points. The numeric field accepts 0.0001 steps.",
    )
    _pair(
        "Suspicious-only activity prevalence (%)",
        identity="suspicion_rate",
        epoch=epoch,
        minimum=0,
        maximum=MAX_CLASS_PERCENT,
        slider_step=FRAUD_SLIDER_STEP,
        number_step=FRAUD_NUMBER_STEP,
        help_text="Share of baseline transactions. This is not confirmed fraud.",
    )
    _pair(
        "Unusual legitimate activity (% of legitimate transactions)",
        identity="unusual",
        epoch=epoch,
        minimum=0,
        maximum=30,
        slider_step=0.1,
        number_step=0.1,
        help_text=(
            "Research-brief display only. The generator creates unusual legitimate rows "
            "with its overlap patterns and does not allocate this percentage."
        ),
    )
    _pair(
        "Additional training examples (excluded from this book)",
        identity="additional",
        epoch=epoch,
        minimum=0,
        maximum=MAX_ADDITIONAL_TRAINING_RECORDS,
        slider_step=100,
        number_step=1,
        help_text=(
            "Recorded on the manifest and not written into the baseline book. "
            "The research brief suggested 50,000. This generator records at most 2,000."
        ),
    )
    _pair(
        "Missing optional data (%)",
        identity="missing",
        epoch=epoch,
        minimum=0,
        maximum=10,
        slider_step=0.1,
        number_step=0.1,
        help_text=(
            "Any value above 0% blocks generation. "
            "This generator does not apply a custom missingness rate."
        ),
    )
    _pair(
        "Distribution drift severity (%)",
        identity="drift",
        epoch=epoch,
        minimum=0,
        maximum=100,
        slider_step=1,
        number_step=1,
        help_text="Any value above 0% blocks generation. Drift is not applied in this generator.",
    )


def _render_distribution(
    title: str,
    prefix: str,
    order: tuple[str, ...],
    labels: dict[str, str],
    epoch: int,
    explanation: str,
) -> None:
    with st.expander(title, expanded=prefix == "fraud"):
        st.caption(explanation)
        st.radio(
            f"{title} allocation mode",
            options=["manual", "normalized"],
            format_func=lambda mode: (
                "Manual percentages" if mode == "manual" else "Normalized weights"
            ),
            key=f"{prefix}_mode_{epoch}",
            horizontal=True,
        )
        for key in order:
            label = labels[key]
            st.markdown(f"**{label}**")
            flags = st.columns(2)
            with flags[0]:
                st.checkbox(
                    f"Enable {label}",
                    key=f"{prefix}_{key}_enabled_{epoch}",
                    help="A disabled category is 0% and is not forced back to one transaction.",
                )
            with flags[1]:
                st.checkbox(
                    f"Lock {label}",
                    key=f"{prefix}_{key}_lock_{epoch}",
                    help="In normalized mode, a locked percentage stays fixed.",
                )
            _pair(
                f"{label} percent",
                identity=f"{prefix}_{key}",
                epoch=epoch,
                minimum=0,
                maximum=100,
                slider_step=0.1,
                number_step=0.1,
                help_text=(
                    "Percent of this panel. Manual mode must total 100% across enabled categories."
                ),
            )


def _render_preview(form: LabForm, preview: LabPreview) -> None:
    st.subheader("Distribution preview")
    st.caption(stage_label(preview_ok=preview.ok, can_generate=preview.can_generate, status=None))
    st.caption("These figures are projected. They are not measured dataset statistics.")
    if not preview.ok:
        st.error(preview.message)
        return
    projected = pd.DataFrame(
        [
            {"projection": "Requested total transactions", "count": preview.n_transactions},
            {"projection": "Expected legitimate transactions", "count": preview.n_legitimate},
            {
                "projection": "Expected confirmed fraudulent transactions",
                "count": preview.n_confirmed,
            },
            {"projection": "Expected suspicious-only transactions", "count": preview.n_suspected},
        ]
    )
    st.dataframe(projected, hide_index=True, width="stretch")
    st.caption(
        "Expected unusual legitimate transactions are not projected. "
        f"The research display value is {form.unusual_legitimate_percent:g}% of legitimate "
        "transactions, "
        "and the generator uses overlap patterns instead of that percentage."
    )
    st.caption(
        f"Expected additional training examples, excluded from this book: "
        f"{preview.additional_training_excluded:,}."
    )
    st.caption(
        f"Requested fraud prevalence {form.confirmed_fraud_percent:g}%. "
        f"Rounded allocation: legitimate {preview.class_percent.get('legitimate', 0):g}%, "
        f"confirmed fraud {preview.class_percent.get('confirmed_fraud', 0):g}%, "
        f"suspicious-only {preview.class_percent.get('suspicious_only', 0):g}%."
    )
    _allocation_table(
        "Projected fraud typology",
        preview.fraud_percent,
        preview.fraud_counts,
        TYPOLOGY_LABELS,
    )
    _allocation_table(
        "Projected suspicious activity",
        preview.suspicion_percent,
        preview.suspicion_counts,
        SUSPICION_LABELS,
    )
    if form.n_transactions >= 10_000:
        st.warning(
            f"Large dataset: {form.n_transactions:,} baseline transactions. "
            "Generation stays in research storage and does not replace the demonstration book. "
            "A 100,000-transaction book is the generator ceiling and was not timed in this console."
        )
    if preview.block_reason:
        st.warning(preview.block_reason)


def _render_generation(form: LabForm, preview: LabPreview, demo: bool) -> None:
    st.subheader("Generation and validation")
    st.caption(
        "Generate runs only from this button. Cancel is not available once the request starts, "
        "because the generator does not publish a row-by-row cancel point. "
        "A second request is ignored while one is running."
    )
    busy = bool(st.session_state.get("lab_busy"))
    if st.button(
        "Generate dataset",
        disabled=busy or not preview.can_generate,
        help="Writes a staged dataset, validates it, and registers it only if validation passes.",
    ):
        if busy:
            st.error("A generation request is already running.")
            return
        st.session_state["lab_busy"] = True
        try:
            with st.spinner("Stage: GENERATE. Staging the book, then validating it."):
                manifest = run_generation(
                    form,
                    lab_root=_lab_root(),
                    project_root=find_project_root(),
                    demo=demo,
                )
            st.session_state["lab_last_id"] = manifest.dataset_id
            st.session_state["lab_error"] = ""
        except (ConfigError, DataValidationError, GenerationError, OSError) as exc:
            st.session_state["lab_error"] = (
                f"{exc} The demonstration book was not changed. "
                "A rejected dataset is not eligible for training."
            )
        finally:
            st.session_state["lab_busy"] = False
    if st.session_state.get("lab_error"):
        st.error(str(st.session_state["lab_error"]))


def _render_measured_result() -> None:
    dataset_id = str(st.session_state.get("lab_last_id", ""))
    if not dataset_id:
        st.info(
            "Measured charts appear after a dataset is generated. "
            "Changing a slider does not create a dataset."
        )
        return
    directory = _lab_root() / dataset_id
    manifest_path = directory / "manifest.json"
    if not manifest_path.is_file():
        st.warning("The last dataset has no manifest.")
        return
    manifest = read_manifest(manifest_path)
    outcome = validation_outcome(manifest.validation_ok, manifest.statistical_warnings)
    st.subheader("Data integrity")
    st.caption(stage_label(preview_ok=True, can_generate=True, status=manifest.status))
    st.write(f"Validation outcome: {outcome}. Dataset id {manifest.dataset_id}.")
    st.caption(
        "Outcome labels are PASS, PASS WITH WARNINGS, or FAIL. "
        "A FAIL result is not eligible for model training."
    )
    if manifest.statistical_warnings:
        for warning in manifest.statistical_warnings:
            st.warning(warning)
    if manifest.validation_errors:
        for error in manifest.validation_errors:
            st.error(error)
    database = directory / "sentinel.db"
    if not database.is_file():
        st.info(
            "Measured charts are unavailable because this dataset was not registered as usable."
        )
        _export_manifest_only(directory, manifest.dataset_id)
        return
    measured = measured_dataset(directory)
    integrity = measured.integrity
    integrity_rows = [
        {"check": label, "measured": integrity[key]} for key, label in _INTEGRITY_LABELS
    ]
    st.dataframe(pd.DataFrame(integrity_rows), hide_index=True, width="stretch")
    st.caption(
        f"Financial reconciliation, measured: {measured.reconciliation['posted']:,} posted and "
        f"{measured.reconciliation['declined']:,} declined. "
        f"Balance reconciliation errors: {integrity['balance_reconciliation_errors']}."
    )
    st.caption(
        f"Generation time recorded on the manifest: {manifest.generation_seconds:g} seconds."
    )
    _render_charts(measured)
    _export_row(directory, manifest.dataset_id)
    _experiment_action(manifest.dataset_id, manifest.purpose, manifest.status, outcome)
    _archive_action(manifest.dataset_id, manifest.purpose, manifest.status)


def _render_charts(measured: object) -> None:
    st.subheader("Measured dataset results")
    st.caption("These charts use the generated files. They are not the projection above.")
    from sentinel.dashboard.lab_measure import MeasuredDataset

    if not isinstance(measured, MeasuredDataset):
        return
    left, right = st.columns(2)
    with left:
        st.plotly_chart(class_mix_figure(measured.class_counts), width="stretch")
        st.dataframe(_count_frame(measured.class_counts), hide_index=True, width="stretch")
    with right:
        st.plotly_chart(typology_count_figure(measured.fraud_counts), width="stretch")
        st.dataframe(_count_frame(measured.fraud_counts), hide_index=True, width="stretch")
    st.plotly_chart(suspicion_count_figure(measured.suspicion_counts), width="stretch")
    st.plotly_chart(channel_count_figure(measured.channel_counts), width="stretch")
    st.dataframe(measured.channel_counts, hide_index=True, width="stretch")
    st.plotly_chart(amount_figure(measured.amount_rows), width="stretch")
    st.plotly_chart(daily_activity_figure(measured.daily), width="stretch")
    st.plotly_chart(overlap_figure(measured.overlap), width="stretch")
    st.dataframe(measured.overlap, hide_index=True, width="stretch")
    st.plotly_chart(customer_activity_figure(measured.customer_activity), width="stretch")
    st.plotly_chart(missingness_figure(measured.missingness), width="stretch")
    st.dataframe(measured.missingness, hide_index=True, width="stretch")


def _experiment_action(dataset_id: str, purpose: str, status: str, outcome: str) -> None:
    if st.button("Select for a research experiment", key=f"experiment-{dataset_id}"):
        if training_eligible(purpose, status, outcome):
            st.session_state["experiment_dataset_id"] = dataset_id
            st.success(
                "This baseline dataset is selected on Training Experiments. "
                "Training starts only when you use that page. "
                "The published operations model was not changed."
            )
        else:
            st.warning(
                "This dataset is not eligible for training. "
                "Only a validated baseline book can be selected. "
                "Locked, stress, drift, and failed datasets stay out of training."
            )


def _archive_action(dataset_id: str, purpose: str, status: str) -> None:
    if purpose in LOCKED_PURPOSES:
        st.caption(
            "This locked evaluation dataset cannot be archived, deleted, or used for training."
        )
        return
    if status != "VALIDATED":
        st.caption("Only a validated dataset can be archived.")
        return
    confirm = st.checkbox(f"Confirm archive for {dataset_id}", key=f"archive_{dataset_id}")
    if st.button("Archive dataset", disabled=not confirm):
        try:
            DatasetRegistry(_lab_root()).archive(dataset_id)
        except ConfigError as exc:
            st.error(str(exc))
        else:
            st.success(
                f"Archived {dataset_id}. The file remains, and the registry status is ARCHIVED."
            )


def _export_row(directory: Path, dataset_id: str) -> None:
    st.subheader("Export")
    st.caption(DISCLAIMER)
    files = (
        ("transactions.csv", "csv/transactions.csv", "text/csv"),
        ("fraud_labels.csv", "csv/fraud_labels.csv", "text/csv"),
        ("manifest.json", "manifest.json", "application/json"),
        ("validation_report.md", "quality_report.md", "text/markdown"),
        ("statistical_summary.json", "quality_report.json", "application/json"),
    )
    columns = st.columns(3)
    for index, (label, relative, mime) in enumerate(files):
        try:
            payload = safe_dataset_file(directory, relative).read_bytes()
        except ConfigError:
            continue
        columns[index % 3].download_button(
            f"Export {label}",
            data=payload,
            file_name=f"{dataset_id}-{label}",
            mime=mime,
            key=f"export_{dataset_id}_{label}",
        )
    columns[0].download_button(
        "Export data dictionary",
        data=data_dictionary_text().encode("utf-8"),
        file_name=f"{dataset_id}-data-dictionary.md",
        mime="text/markdown",
        key=f"export_{dataset_id}_dictionary",
    )
    config = json.dumps(form_to_payload(st.session_state["lab_form"]), indent=2, sort_keys=True)
    columns[1].download_button(
        "Export JSON configuration",
        data=config.encode("utf-8"),
        file_name=f"{dataset_id}-configuration.json",
        mime="application/json",
        key=f"export_{dataset_id}_config",
    )


def _export_manifest_only(directory: Path, dataset_id: str) -> None:
    exports = (
        ("manifest.json", "manifest"),
        ("quality_report.md", "validation report"),
    )
    for relative, label in exports:
        path = directory / relative
        if path.is_file():
            st.download_button(
                f"Export {label}",
                data=path.read_bytes(),
                file_name=f"{dataset_id}-{path.name}",
                key=f"rejected_{dataset_id}_{path.name}",
            )


def _registry_filters(frame: pd.DataFrame) -> pd.DataFrame:
    columns = st.columns(3)
    with columns[0]:
        query = st.text_input("Search datasets", help="Matches dataset id, name, or seed.")
    with columns[1]:
        statuses = ["All", *sorted(frame["validation_status"].astype(str).unique())]
        status = st.selectbox("Validation status", options=statuses)
    with columns[2]:
        purposes = ["All", *sorted(frame["purpose"].astype(str).unique())]
        purpose = st.selectbox("Purpose filter", options=purposes)
    filtered = filter_registry(frame, query=query, status=status, purpose=purpose)
    sort = st.selectbox(
        "Sort",
        options=["Newest", "Name", "Transactions", "Confirmed fraud percent"],
    )
    if filtered.empty:
        return filtered
    if sort == "Name":
        return filtered.sort_values("name", kind="mergesort")
    if sort == "Transactions":
        return filtered.sort_values("transactions", ascending=False, kind="mergesort")
    if sort == "Confirmed fraud percent":
        return filtered.sort_values("confirmed_fraud_percent", ascending=False, kind="mergesort")
    return filtered


def _render_dataset_detail(lab_root: Path, dataset_id: str) -> None:
    directory = lab_root / dataset_id
    manifest = read_manifest(directory / "manifest.json")
    outcome = validation_outcome(manifest.validation_ok, manifest.statistical_warnings)
    st.write(
        f"Dataset {manifest.dataset_id}. Validation outcome: {outcome}. "
        f"Status: {manifest.status}. Purpose: {manifest.purpose}."
    )
    if manifest.generator_version != GENERATOR_VERSION:
        st.warning(
            f"This dataset was generated with {manifest.generator_version}. "
            f"The current generator is {GENERATOR_VERSION}."
        )
    with st.expander("Manifest"):
        st.text(json.dumps(manifest.to_dict(), indent=2, sort_keys=True))
    report = directory / "quality_report.md"
    with st.expander("Validation report"):
        if report.is_file():
            st.text(report.read_text(encoding="utf-8"))
        else:
            st.info("No validation report file is stored for this dataset.")
    columns = st.columns(3)
    with columns[0]:
        if st.button("Load configuration"):
            loaded, warning = form_from_manifest(manifest)
            st.session_state["lab_form"] = loaded
            st.session_state["lab_import_warning"] = warning
            st.session_state["lab_epoch"] = int(st.session_state["lab_epoch"]) + 1
            st.success("Configuration loaded into the laboratory form.")
    with columns[1]:
        _archive_action(dataset_id, manifest.purpose, manifest.status)
    with columns[2]:
        _experiment_action(manifest.dataset_id, manifest.purpose, manifest.status, outcome)
    if (directory / "sentinel.db").is_file():
        _export_row(directory, dataset_id)
        measured = measured_dataset(directory)
        _render_charts(measured)
    else:
        st.info("This dataset has no measured tables to chart.")
        _export_manifest_only(directory, dataset_id)


def _render_comparison(lab_root: Path) -> None:
    st.subheader("Compare validated datasets")
    registry = DatasetRegistry(lab_root)
    validated = [
        dataset_id
        for dataset_id, entry in registry.entries().items()
        if entry.get("status") == "VALIDATED" and (lab_root / dataset_id / "sentinel.db").is_file()
    ]
    if len(validated) < 2:
        st.info("Comparison appears after this session has two validated datasets.")
        return
    left_id, right_id = st.columns(2)
    with left_id:
        left = st.selectbox("First dataset", options=validated, key="compare_left")
    with right_id:
        right = st.selectbox("Second dataset", options=validated, index=1, key="compare_right")
    if left == right:
        st.warning("Choose two different datasets.")
        return
    measured_left = measured_dataset(lab_root / left)
    measured_right = measured_dataset(lab_root / right)
    table = comparison_rows(measured_left, measured_right)
    st.dataframe(table, hide_index=True, width="stretch")
    left_name = str(table.columns[1])
    right_name = str(table.columns[2])
    st.plotly_chart(comparison_figure(table, left_name, right_name), width="stretch")
    st.caption("Comparison uses measured class counts from each dataset, not the projection.")


def _pair(
    label: str,
    *,
    identity: str,
    epoch: int,
    minimum: float,
    maximum: float,
    slider_step: float,
    number_step: float,
    help_text: str,
    slider_minimum: float | None = None,
) -> None:
    slider_min = minimum if slider_minimum is None else slider_minimum
    slider_key = f"{identity}_slider_{epoch}"
    number_key = f"{identity}_number_{epoch}"
    number = _number(st.session_state.get(number_key, minimum), minimum, maximum, number_step)
    if slider_key not in st.session_state:
        st.session_state[number_key] = number
        displayed = min(maximum, max(slider_min, float(number)))
        st.session_state[slider_key] = _number(displayed, slider_min, maximum, slider_step)
    left, right = st.columns([3, 1])
    with left:
        st.slider(
            label,
            min_value=_bound(slider_min, slider_step),
            max_value=_bound(maximum, slider_step),
            step=_bound(slider_step, slider_step),
            key=slider_key,
            on_change=_sync_slider,
            args=(slider_key, number_key, slider_min, maximum, slider_step),
            help=help_text,
        )
    with right:
        st.number_input(
            f"{label} value",
            min_value=_bound(minimum, number_step),
            max_value=_bound(maximum, number_step),
            step=_bound(number_step, number_step),
            key=number_key,
            on_change=_sync_number,
            args=(slider_key, number_key, minimum, maximum, number_step, slider_min, slider_step),
            help=help_text,
        )


def _assign_control(key: str, value: int | float) -> None:
    current = st.session_state.get(key)
    if current is None or float(current) != float(value):
        st.session_state[key] = value


def _sync_slider(
    slider_key: str,
    number_key: str,
    minimum: float,
    maximum: float,
    step: float,
) -> None:
    snapped = _number(float(st.session_state[slider_key]), minimum, maximum, step)
    _assign_control(slider_key, snapped)
    _assign_control(number_key, snapped)


def _sync_number(
    slider_key: str,
    number_key: str,
    minimum: float,
    maximum: float,
    number_step: float,
    slider_minimum: float,
    slider_step: float,
) -> None:
    snapped = _number(float(st.session_state[number_key]), minimum, maximum, number_step)
    _assign_control(number_key, snapped)
    displayed = min(maximum, max(slider_minimum, float(snapped)))
    _assign_control(slider_key, _number(displayed, slider_minimum, maximum, slider_step))


def _hydrate(form: LabForm, epoch: int) -> None:
    _put(f"name_{epoch}", form.name)
    _put(f"description_{epoch}", form.description)
    _put(f"purpose_{epoch}", form.purpose)
    _put(f"seed_{epoch}", form.seed)
    _put_pair(
        "transactions",
        epoch,
        form.n_transactions,
        MIN_TRANSACTIONS,
        MAX_TRANSACTIONS,
        1_000,
        10,
        1_000,
    )
    _put_pair("customers", epoch, form.n_customers, MIN_CUSTOMERS, MAX_CUSTOMERS, 50, 5, 50)
    _put_pair("period", epoch, form.period_days, MIN_PERIOD_DAYS, MAX_PERIOD_DAYS, 1, 1, None)
    _put_pair(
        "fraud_rate",
        epoch,
        form.confirmed_fraud_percent,
        0,
        MAX_CLASS_PERCENT,
        0.1,
        FRAUD_NUMBER_STEP,
        None,
    )
    _put_pair(
        "suspicion_rate",
        epoch,
        form.suspicious_percent,
        0,
        MAX_CLASS_PERCENT,
        0.1,
        FRAUD_NUMBER_STEP,
        None,
    )
    _put_pair("unusual", epoch, form.unusual_legitimate_percent, 0, 30, 0.1, 0.1, None)
    _put_pair(
        "additional",
        epoch,
        form.additional_training_records,
        0,
        MAX_ADDITIONAL_TRAINING_RECORDS,
        100,
        1,
        None,
    )
    _put_pair("missing", epoch, form.missing_optional_percent, 0, 10, 0.1, 0.1, None)
    _put_pair("drift", epoch, form.drift_severity, 0, 100, 1, 1, None)
    _hydrate_panel("fraud", form.fraud, TYPOLOGY_ORDER, epoch)
    _hydrate_panel("suspicion", form.suspicion, SUSPICION_ORDER, epoch)


def _hydrate_panel(
    prefix: str,
    panel: DistributionPanel,
    order: tuple[str, ...],
    epoch: int,
) -> None:
    _put(f"{prefix}_mode_{epoch}", panel.mode)
    for key in order:
        _put(f"{prefix}_{key}_enabled_{epoch}", panel.enabled.get(key, True))
        _put(f"{prefix}_{key}_lock_{epoch}", panel.locked.get(key, False))
        _put_pair(f"{prefix}_{key}", epoch, panel.values.get(key, 0.0), 0, 100, 0.1, 0.1, None)


def _put_pair(
    identity: str,
    epoch: int,
    current: float,
    minimum: float,
    maximum: float,
    slider_step: float,
    number_step: float,
    slider_minimum: float | None,
) -> None:
    number_key = f"{identity}_number_{epoch}"
    slider_key = f"{identity}_slider_{epoch}"
    if number_key in st.session_state:
        return
    number = _number(current, minimum, maximum, number_step)
    slider_min = minimum if slider_minimum is None else slider_minimum
    displayed = min(maximum, max(slider_min, float(number)))
    st.session_state[number_key] = number
    st.session_state[slider_key] = _number(displayed, slider_min, maximum, slider_step)


def _read_form(epoch: int) -> LabForm:
    return LabForm(
        name=str(st.session_state[f"name_{epoch}"]).strip(),
        description=str(st.session_state[f"description_{epoch}"]).strip(),
        purpose=str(st.session_state[f"purpose_{epoch}"]),
        seed=int(st.session_state[f"seed_{epoch}"]),
        n_transactions=int(st.session_state["transactions_number_" + str(epoch)]),
        n_customers=int(st.session_state[f"customers_number_{epoch}"]),
        period_days=int(st.session_state[f"period_number_{epoch}"]),
        confirmed_fraud_percent=float(st.session_state[f"fraud_rate_number_{epoch}"]),
        suspicious_percent=float(st.session_state[f"suspicion_rate_number_{epoch}"]),
        unusual_legitimate_percent=float(st.session_state[f"unusual_number_{epoch}"]),
        additional_training_records=int(st.session_state[f"additional_number_{epoch}"]),
        missing_optional_percent=float(st.session_state[f"missing_number_{epoch}"]),
        drift_severity=float(st.session_state[f"drift_number_{epoch}"]),
        fraud=_read_panel("fraud", TYPOLOGY_ORDER, epoch),
        suspicion=_read_panel("suspicion", SUSPICION_ORDER, epoch),
    )


def _read_panel(prefix: str, order: tuple[str, ...], epoch: int) -> DistributionPanel:
    return DistributionPanel(
        mode=str(st.session_state[f"{prefix}_mode_{epoch}"]),
        values={key: float(st.session_state[f"{prefix}_{key}_number_{epoch}"]) for key in order},
        locked={key: bool(st.session_state[f"{prefix}_{key}_lock_{epoch}"]) for key in order},
        enabled={key: bool(st.session_state[f"{prefix}_{key}_enabled_{epoch}"]) for key in order},
    )


def _allocation_table(
    title: str,
    percents: dict[str, float],
    counts: dict[str, int],
    labels: dict[str, str],
) -> None:
    st.markdown(f"**{title}**")
    rows = [
        {
            "category": labels.get(key, key),
            "projected_percent": percents.get(key, 0.0),
            "expected_transactions": counts.get(key, 0),
        }
        for key in percents
    ]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def _count_frame(counts: dict[str, int]) -> pd.DataFrame:
    rows = [{"category": key, "measured_rows": value} for key, value in counts.items()]
    return pd.DataFrame(rows)


def _import_upload(upload: object) -> None:
    token = f"{getattr(upload, 'name', 'config')}:{getattr(upload, 'size', 0)}"
    if st.session_state.get("lab_import_token") == token:
        return
    try:
        text = upload.getvalue().decode("utf-8")  # type: ignore[attr-defined]
        form, warning = load_json_config(text)
    except (ConfigError, UnicodeError) as exc:
        st.error(str(exc))
        return
    st.session_state["lab_form"] = form
    st.session_state["lab_import_warning"] = warning
    st.session_state["lab_import_token"] = token
    st.session_state["lab_epoch"] = int(st.session_state["lab_epoch"]) + 1
    st.rerun()


def _load_saved(name: str) -> None:
    path = _lab_root() / "saved" / name
    try:
        form, warning = load_json_config(path.read_text(encoding="utf-8"))
    except (ConfigError, OSError) as exc:
        st.error(str(exc))
        return
    st.session_state["lab_form"] = form
    st.session_state["lab_import_warning"] = warning
    st.session_state["lab_epoch"] = int(st.session_state["lab_epoch"]) + 1
    st.rerun()


def _saved_configs() -> list[str]:
    folder = _lab_root() / "saved"
    if not folder.is_dir():
        return []
    return sorted(path.name for path in folder.glob("*.json"))


def _lab_root() -> Path:
    project = find_project_root()
    demo = demo_mode_enabled()
    if demo:
        session_id = str(st.session_state.get("demo_session_id", ""))
    else:
        session_id = str(st.session_state.get("lab_session_id", "local"))
    if not session_id:
        session_id = "browser"
    return lab_storage(project, demo=demo, session_id=session_id)


def _active_dataset_note() -> None:
    if demo_mode_enabled():
        profile = "baseline"
    else:
        profile = str(st.session_state.get("profile", "baseline"))
    settings = load_settings(profile=profile)
    st.info(
        f"Active operations dataset: {settings.database_path.name}. "
        "Laboratory datasets stay in research storage. "
        "This page does not replace the demonstration book, and there is no control here "
        "that activates a laboratory dataset for the operations console."
    )


def _dataset_label(row: pd.Series) -> str:
    return f"{row['dataset_id']} · {row['name']}"


def _put(key: str, value: object) -> None:
    if key not in st.session_state:
        st.session_state[key] = value


def _number(value: float, minimum: float, maximum: float, step: float) -> int | float:
    snapped = snap_control(float(value), minimum=minimum, maximum=maximum, step=step)
    if float(step).is_integer() and float(minimum).is_integer():
        return int(snapped)
    return round(snapped, 4)


def _bound(value: float, step: float) -> int | float:
    if float(step).is_integer() and float(value).is_integer():
        return int(value)
    return float(value)
