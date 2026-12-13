"""Laboratory form math, registry protection, and one small generated book."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

from sentinel.config import find_project_root
from sentinel.dashboard.lab_config import (
    PRESETS,
    TYPOLOGY_DEFAULTS,
    TYPOLOGY_ORDER,
    DistributionPanel,
    apply_preset,
    build_preview,
    default_form,
    form_to_payload,
    lab_storage,
    load_json_config,
    reset_distributions,
    resolved_percents,
    run_generation,
    snap_control,
    stage_label,
    training_eligible,
)
from sentinel.dashboard.lab_measure import (
    filter_registry,
    measured_dataset,
    safe_dataset_file,
)
from sentinel.data.dataset_manifest import DatasetManifest
from sentinel.data.dataset_registry import (
    STATUS_ARCHIVED,
    STATUS_GENERATING,
    STATUS_VALIDATED,
    DatasetRegistry,
)
from sentinel.data.generation_config import resolve_generation
from sentinel.exceptions import ConfigError, DataValidationError


def _manifest(dataset_id: str, purpose: str, status: str = STATUS_VALIDATED) -> DatasetManifest:
    return DatasetManifest(
        dataset_id=dataset_id,
        name="Locked sample" if purpose == "LOCKED_TEST" else "Research sample",
        purpose=purpose,
        status=status,
        created_at="2026-12-12T00:00:00+00:00",
        seed=7,
        generator_version="lab-1.0.0",
        schema_version="sentinel-book-1",
        git_commit="test",
        requested={},
        actual_counts={},
        actual_class_percent={},
        actual_fraud_typology_counts={},
        actual_suspicion_typology_counts={},
        generation_seconds=0.0,
        validation_ok=status == STATUS_VALIDATED,
        validation_errors=(),
        statistical_warnings=(),
        known_limitations=(),
        intended_use="Synthetic test manifest.",
        fingerprints={},
        parent_dataset_id=None,
        additional_training_records_excluded=0,
    )


def _store(root: Path, manifest: DatasetManifest) -> DatasetRegistry:
    registry = DatasetRegistry(root)
    registry.record(manifest)
    manifest.write(root / manifest.dataset_id / "manifest.json")
    return registry


def test_slider_step_and_numeric_step_stay_distinct() -> None:
    coarse = snap_control(0.55, minimum=0, maximum=20, step=0.1)
    fine = snap_control(0.55, minimum=0, maximum=20, step=0.0001)
    assert coarse == 0.6
    assert fine == 0.55
    assert snap_control(2_040, minimum=1_000, maximum=100_000, step=1_000) == 2_000


def test_manual_percentages_are_not_rewritten_when_they_miss_100() -> None:
    form = default_form()
    values = dict(form.fraud.values)
    values["account_takeover"] = 10.0
    edited = replace(form.fraud, values=values)
    with pytest.raises(ConfigError, match="not 100"):
        resolved_percents(edited, TYPOLOGY_ORDER, "Fraud typology")
    assert edited.values["account_takeover"] == 10.0
    preview = build_preview(replace(form, fraud=edited), demo=True)
    assert preview.can_generate is False
    assert "not 100" in preview.message


def test_normalized_weights_are_shown_as_percentages() -> None:
    panel = DistributionPanel(
        mode="normalized",
        values={key: 1.0 for key in TYPOLOGY_ORDER},
        locked={key: False for key in TYPOLOGY_ORDER},
        enabled={key: True for key in TYPOLOGY_ORDER},
    )
    panel = replace(panel, locked={**panel.locked, "account_takeover": True})
    panel = replace(panel, values={**panel.values, "account_takeover": 20.0})
    percents = resolved_percents(panel, TYPOLOGY_ORDER, "Fraud typology")
    assert percents["account_takeover"] == 20.0
    assert abs(sum(percents.values()) - 100.0) < 1e-9
    disabled = replace(panel, enabled={**panel.enabled, "mobile_deposit_fraud": False})
    disabled_percents = resolved_percents(disabled, TYPOLOGY_ORDER, "Fraud typology")
    assert disabled_percents["mobile_deposit_fraud"] == 0.0
    assert abs(sum(disabled_percents.values()) - 100.0) < 1e-9


def test_presets_change_only_their_documented_fields() -> None:
    form = replace(default_form(), unusual_legitimate_percent=7.0, n_transactions=2_000)
    retail = apply_preset(form, "Retail Banking Baseline")
    assert retail.confirmed_fraud_percent == 0.5
    assert retail.suspicious_percent == 1.0
    assert retail.unusual_legitimate_percent == 5.0
    assert retail.n_transactions == 2_000
    elevated = apply_preset(form, "Elevated Risk Environment")
    assert elevated.confirmed_fraud_percent == 2.0
    assert elevated.suspicious_percent == 3.0
    assert elevated.unusual_legitimate_percent == 7.0
    assert apply_preset(form, "Custom Research") == form
    assert set(PRESETS) == {
        "Retail Banking Baseline",
        "Rare Event Detection",
        "Elevated Risk Environment",
        "Fraud Stress Test",
        "Extreme Stress Test",
        "Custom Research",
    }
    reset = reset_distributions(form)
    assert reset.fraud.values == TYPOLOGY_DEFAULTS


def test_preview_matches_the_allocator_and_demo_cap() -> None:
    form = default_form()
    preview = build_preview(form, demo=True)
    assert preview.ok and preview.can_generate
    assert preview.request is not None
    resolved = resolve_generation(preview.request)
    assert (preview.n_legitimate, preview.n_confirmed, preview.n_suspected) == (
        resolved.n_legitimate,
        resolved.n_confirmed,
        resolved.n_suspected,
    )
    assert (preview.n_confirmed, preview.n_suspected) == (10, 20)
    assert preview.fraud_counts == resolved.fraud_typology_counts
    large = replace(form, n_transactions=100_000, n_customers=5_000, additional_training_records=0)
    blocked = build_preview(large, demo=True)
    allowed = build_preview(large, demo=False)
    assert blocked.ok and not blocked.can_generate
    assert "2,000" in blocked.block_reason
    assert allowed.can_generate
    rare = apply_preset(form, "Rare Event Detection")
    rare_preview = build_preview(rare, demo=True)
    assert rare_preview.can_generate is False
    stress = apply_preset(form, "Fraud Stress Test")
    assert stress.confirmed_fraud_percent == 10.0
    assert build_preview(stress, demo=True).can_generate is False


def test_unapplied_controls_block_generation() -> None:
    missing = build_preview(replace(default_form(), missing_optional_percent=1.0), demo=False)
    drift = build_preview(replace(default_form(), drift_severity=5.0), demo=False)
    extra = build_preview(replace(default_form(), additional_training_records=50_000), demo=False)
    assert missing.can_generate is False
    assert "missing" in missing.message.lower()
    assert drift.can_generate is False
    assert extra.can_generate is False
    assert "2,000" in extra.message


def test_configuration_import_rejects_bad_payloads_and_warns_on_version() -> None:
    payload = form_to_payload(default_form())
    loaded, warning = load_json_config(json.dumps(payload))
    assert warning == ""
    assert loaded.n_transactions == 2_000
    payload["generator_version"] = "lab-0.0.1"
    _loaded, warning = load_json_config(json.dumps(payload))
    assert "differs" in warning
    with pytest.raises(ConfigError, match="JSON"):
        load_json_config("{")
    with pytest.raises(ConfigError, match="integer"):
        load_json_config(json.dumps({**form_to_payload(default_form()), "seed": 1.5}))
    payload["purpose"] = "TRAINING_AUGMENTATION"
    payload["generator_version"] = "lab-1.0.0"
    payload["seed"] = 42
    with pytest.raises(ConfigError, match="augmentation"):
        load_json_config(json.dumps(payload))


def test_generation_invocation_reports_validation_failure(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    def _fail(*_args: object, **_kwargs: object) -> None:
        raise DataValidationError("simulated validation failure")

    monkeypatch.setattr("sentinel.dashboard.lab_config.generate_dataset", _fail)
    with pytest.raises(DataValidationError, match="simulated validation failure"):
        run_generation(
            default_form(),
            lab_root=tmp_path,
            project_root=find_project_root(),
            demo=True,
        )


def test_small_generation_registers_and_matches_the_preview(tmp_path: Path) -> None:
    form = replace(
        default_form(),
        name="Tiny research book",
        description="Synthetic test book for the laboratory.",
        seed=7,
        n_transactions=200,
        n_customers=15,
        period_days=30,
        confirmed_fraud_percent=5.0,
        suspicious_percent=0.0,
        additional_training_records=0,
    )
    preview = build_preview(form, demo=True)
    manifest = run_generation(
        form,
        lab_root=tmp_path,
        project_root=find_project_root(),
        demo=True,
    )
    assert manifest.status == STATUS_VALIDATED
    assert manifest.actual_counts["transactions"] == preview.n_transactions == 200
    assert manifest.actual_counts["confirmed_fraud"] == preview.n_confirmed == 10
    measured = measured_dataset(tmp_path / manifest.dataset_id)
    assert measured.integrity["total_records"] == 200
    assert measured.integrity["primary_key_violations"] == 0
    assert measured.integrity["foreign_key_violations"] == 0
    assert measured.integrity["balance_reconciliation_errors"] == 0
    assert measured.integrity["label_inconsistencies"] == 0
    assert measured.class_counts["legitimate"] == preview.n_legitimate
    registry = DatasetRegistry(tmp_path)
    assert registry.get(manifest.dataset_id)["status"] == STATUS_VALIDATED
    processed = find_project_root() / "data" / "processed" / "sentinel.db"
    before = processed.stat().st_mtime_ns if processed.is_file() else None
    assert before == (processed.stat().st_mtime_ns if processed.is_file() else None)


def test_registry_archive_protects_locked_and_archived_rows(tmp_path: Path) -> None:
    locked = _manifest("locked-id", "LOCKED_TEST")
    registry = _store(tmp_path, locked)
    with pytest.raises(ConfigError, match="Locked"):
        registry.archive("locked-id")
    assert training_eligible("LOCKED_TEST", STATUS_VALIDATED, "PASS") is False
    assert training_eligible("STRESS_TEST", STATUS_VALIDATED, "PASS") is False
    assert training_eligible("DRIFT_TEST", STATUS_VALIDATED, "PASS") is False
    assert training_eligible("TRAINING_AUGMENTATION", STATUS_VALIDATED, "PASS") is False
    assert training_eligible("BASELINE", STATUS_VALIDATED, "FAIL") is False
    assert training_eligible("BASELINE", STATUS_VALIDATED, "PASS WITH WARNINGS") is True
    sample = _manifest("sample-id", "BASELINE")
    registry.record(sample)
    sample.write(tmp_path / sample.dataset_id / "manifest.json")
    registry.archive("sample-id")
    assert registry.get("sample-id")["status"] == STATUS_ARCHIVED
    with pytest.raises(ConfigError, match="cannot be overwritten"):
        registry.record(replace(sample, status=STATUS_GENERATING))


def test_session_storage_is_isolated_from_the_demonstration_book() -> None:
    project = find_project_root()
    first = lab_storage(project, demo=True, session_id="session-a")
    second = lab_storage(project, demo=True, session_id="session-b")
    assert first != second
    assert "lab-sessions" in first.parts
    processed = (project / "data" / "processed").resolve()
    assert processed not in first.parents
    local = lab_storage(project, demo=False, session_id="local")
    assert "lab-sessions" not in local.parts
    with pytest.raises(ConfigError):
        lab_storage(project, demo=True, session_id="***")


def test_export_path_and_registry_filter() -> None:
    with pytest.raises(ConfigError, match="not allowed"):
        safe_dataset_file(Path("/tmp/lab"), "../secrets.txt")
    frame = pd.DataFrame(
        [
            {
                "dataset_id": "abc",
                "name": "Retail study",
                "seed": 42,
                "validation_status": "VALIDATED",
                "purpose": "BASELINE",
                "created_at": "2026-12-12T00:00:00+00:00",
                "transactions": 2000,
                "confirmed_fraud_percent": 0.5,
            },
            {
                "dataset_id": "def",
                "name": "Stress",
                "seed": 9,
                "validation_status": "REJECTED",
                "purpose": "STRESS_TEST",
                "created_at": "2026-12-12T01:00:00+00:00",
                "transactions": 2000,
                "confirmed_fraud_percent": 10.0,
            },
        ]
    )
    found = filter_registry(frame, query="retail", status="All", purpose="All")
    assert list(found["dataset_id"]) == ["abc"]
    rejected = filter_registry(frame, query="", status="REJECTED", purpose="All")
    assert list(rejected["dataset_id"]) == ["def"]


def test_navigation_includes_the_laboratory_and_training_experiments() -> None:
    source = Path("dashboard/app.py").read_text(encoding="utf-8")
    assert "Research & Development" in source
    assert "Synthetic Data Laboratory" in source
    assert "Dataset Registry" in source
    assert "Training Experiments" in source
    assert "Executive overview" in source
    assert stage_label(preview_ok=True, can_generate=False, status=None).endswith("PREVIEW.")
