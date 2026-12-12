"""Lab generation keeps exact counts and does not replace a validated dataset."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sentinel.data.allocation import expand_categories
from sentinel.data.constants import TYPOLOGY_ORDER, TYPOLOGY_WEIGHTS
from sentinel.data.dataset_registry import STATUS_REJECTED, STATUS_VALIDATED, DatasetRegistry
from sentinel.data.generation_config import (
    GenerationRequest,
    resolve_generation,
)
from sentinel.data.generation_engine import generate_dataset
from sentinel.exceptions import ConfigError, DataValidationError


def _request(**overrides: object) -> GenerationRequest:
    fraud, suspicion = GenerationRequest.baseline_mix()
    payload: dict[str, object] = {
        "name": "Lab sample",
        "description": "Synthetic lab book for tests.",
        "purpose": "BASELINE",
        "seed": 7,
        "n_transactions": 200,
        "n_customers": 15,
        "period_days": 30,
        "confirmed_fraud_percent": 5.0,
        "suspicious_percent": 0.0,
        "fraud_typology_percent": fraud,
        "suspicion_typology_percent": suspicion,
        "n_merchants": 44,
        "n_counterparties": 40,
    }
    payload.update(overrides)
    return GenerationRequest(**payload)  # type: ignore[arg-type]


def test_class_shares_stay_at_the_requested_percents() -> None:
    resolved = resolve_generation(
        _request(
            n_transactions=400,
            n_customers=45,
            confirmed_fraud_percent=5.0,
            suspicious_percent=5.0,
        )
    )
    assert (resolved.n_legitimate, resolved.n_confirmed, resolved.n_suspected) == (360, 20, 20)


def test_typology_percentages_are_not_silently_rescaled() -> None:
    fraud, _suspicion = GenerationRequest.baseline_mix()
    fraud = dict(fraud)
    fraud["card_not_present"] = 20.0
    with pytest.raises(ConfigError, match="not 100"):
        resolve_generation(_request(fraud_typology_percent=fraud))


def test_exact_class_and_typology_allocation_matches_the_verified_method() -> None:
    resolved = resolve_generation(_request())
    assert (resolved.n_legitimate, resolved.n_confirmed, resolved.n_suspected) == (190, 10, 0)
    labels = expand_categories(TYPOLOGY_WEIGHTS, 10, TYPOLOGY_ORDER, at_least_one=True)
    expected = {key: labels.count(key) for key in TYPOLOGY_ORDER}
    assert resolved.fraud_typology_counts == expected
    assert sum(resolved.fraud_typology_counts.values()) == 10
    assert sum(resolved.suspicion_typology_counts.values()) == 0


def test_zero_fraud_is_an_accepted_edge() -> None:
    resolved = resolve_generation(
        _request(
            name="No fraud",
            n_transactions=40,
            n_customers=5,
            confirmed_fraud_percent=0.0,
            suspicious_percent=0.0,
        )
    )
    assert resolved.n_confirmed == 0
    assert resolved.n_legitimate == 40
    assert set(resolved.fraud_typology_counts.values()) == {0}


def test_unsupported_overrides_are_rejected() -> None:
    with pytest.raises(ConfigError, match="channel mix"):
        resolve_generation(_request(channel_percent={"wire": 100.0}))
    with pytest.raises(ConfigError, match="missing-data"):
        resolve_generation(_request(missing_optional_percent=5.0))
    with pytest.raises(ConfigError, match="drift"):
        resolve_generation(_request(drift_severity=0.2))
    with pytest.raises(ConfigError, match="overlap patterns"):
        resolve_generation(_request(unusual_legitimate_percent=10.0))


def test_bounds_reject_impossible_sizes() -> None:
    with pytest.raises(ConfigError, match="n_transactions"):
        resolve_generation(_request(n_transactions=39))
    with pytest.raises(ConfigError, match="n_transactions"):
        resolve_generation(_request(n_transactions=100_001))
    with pytest.raises(ConfigError, match="confirmed_fraud_percent"):
        resolve_generation(_request(confirmed_fraud_percent=21.0))
    with pytest.raises(ConfigError, match="customers required"):
        resolve_generation(_request(n_customers=10))


def test_rejected_generation_is_kept_out_of_the_registry_as_valid(
    project_root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise DataValidationError("balances do not reconcile")

    monkeypatch.setattr("sentinel.data.generation_engine.generate_book", fail)
    with pytest.raises(DataValidationError, match="balances"):
        generate_dataset(_request(), lab_root=tmp_path / "lab", project_root=project_root)
    registry = json.loads((tmp_path / "lab" / "registry.json").read_text(encoding="utf-8"))
    status = next(iter(registry["datasets"].values()))["status"]
    assert status == STATUS_REJECTED
    assert list((tmp_path / "lab").rglob("sentinel.db")) == []
    reports = list((tmp_path / "lab").rglob("quality_report.json"))
    assert reports
    body = json.loads(reports[0].read_text(encoding="utf-8"))
    assert body["validation_ok"] is False


def test_lab_book_reconciles_and_is_immutable(project_root: Path, tmp_path: Path) -> None:
    lab = tmp_path / "lab"
    request = _request(additional_training_records=25)
    first = generate_dataset(request, lab_root=lab, project_root=project_root)
    second = generate_dataset(request, lab_root=lab, project_root=project_root)
    assert first.status == STATUS_VALIDATED
    assert second.dataset_id == first.dataset_id
    assert second.created_at == first.created_at
    assert first.actual_counts["transactions"] == 200
    assert first.actual_counts["confirmed_fraud"] == 10
    assert first.actual_counts["legitimate"] == 190
    assert first.additional_training_records_excluded == 25
    assert first.actual_fraud_typology_counts == resolve_generation(request).fraud_typology_counts
    assert (lab / first.dataset_id / "manifest.json").is_file()
    assert (lab / first.dataset_id / "quality_report.md").is_file()
    assert first.fingerprints["transactions.csv"]

    other = tmp_path / "other"
    replica = generate_dataset(request, lab_root=other, project_root=project_root)
    assert replica.fingerprints["transactions.csv"] == first.fingerprints["transactions.csv"]
    assert replica.fingerprints["fraud_labels.csv"] == first.fingerprints["fraud_labels.csv"]

    changed = generate_dataset(
        _request(name="Lab sample two", description="A second configuration."),
        lab_root=lab,
        project_root=project_root,
    )
    assert changed.dataset_id != first.dataset_id
    assert (lab / first.dataset_id / "sentinel.db").is_file()
    registry = DatasetRegistry(lab)
    assert registry.get(first.dataset_id)["status"] == STATUS_VALIDATED
    with pytest.raises(ConfigError, match="cannot be overwritten"):
        registry.record(first)


def test_zero_fraud_book_keeps_legitimate_labels(project_root: Path, tmp_path: Path) -> None:
    manifest = generate_dataset(
        _request(
            name="Legitimate only",
            description="Edge book with no confirmed fraud.",
            n_transactions=40,
            n_customers=5,
            confirmed_fraud_percent=0.0,
        ),
        lab_root=tmp_path / "lab",
        project_root=project_root,
    )
    assert manifest.validation_ok
    assert manifest.actual_counts["confirmed_fraud"] == 0
    assert manifest.actual_counts["transactions"] == 40
    assert manifest.actual_counts["legitimate"] == 40
