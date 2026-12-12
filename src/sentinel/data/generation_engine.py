"""Generate one lab dataset without touching the verified baseline book."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import time
from pathlib import Path

import pandas as pd

from sentinel.config import ProfileConfig, Settings, load_settings
from sentinel.data.dataset_manifest import DatasetManifest, read_manifest, utc_now
from sentinel.data.dataset_registry import (
    STATUS_GENERATING,
    STATUS_REJECTED,
    STATUS_VALIDATED,
    STATUS_VALIDATING,
    DatasetRegistry,
)
from sentinel.data.generate import generate_book
from sentinel.data.generation_config import (
    GENERATOR_VERSION,
    SCHEMA_VERSION,
    GenerationRequest,
    ResolvedGeneration,
    resolve_generation,
)
from sentinel.data.statistical_validator import assess_book
from sentinel.database.session import make_engine
from sentinel.exceptions import ConfigError, DataValidationError, GenerationError

KNOWN_LIMITATIONS: tuple[str, ...] = (
    "Baseline transaction count excludes additional training rows. Those rows are not written.",
    "Channel mix, missingness, and drift stay with the verified simulator.",
    "Unusual legitimate activity comes from overlap patterns, not a prevalence percentage.",
    "Internal transfers, branch transactions, and reversals are not separate instruments.",
    "Each confirmed-fraud row is one incident. The transaction id is the incident key.",
    "No external population benchmark is attached.",
    "A lab dataset does not replace data/processed/sentinel.db.",
)

_EMPTY_COUNTS = {
    "transactions": 0,
    "legitimate": 0,
    "confirmed_fraud": 0,
    "suspected_activity": 0,
}

_TABLES = (
    "customers",
    "accounts",
    "merchants",
    "counterparties",
    "devices",
    "account_events",
    "transactions",
    "fraud_labels",
)


def generate_dataset(
    request: GenerationRequest,
    *,
    lab_root: Path,
    project_root: Path,
) -> DatasetManifest:
    """Allocate, generate, validate, and register one immutable dataset version."""
    resolved = resolve_generation(request)
    dataset_id = _dataset_id(resolved)
    lab_root = lab_root.resolve()
    project_root = project_root.resolve()
    dataset_dir = (lab_root / dataset_id).resolve()
    _reject_baseline_target(project_root, lab_root, dataset_dir)
    registry = DatasetRegistry(lab_root)
    existing = registry.get(dataset_id)
    manifest_path = dataset_dir / "manifest.json"
    if existing and existing.get("status") == STATUS_VALIDATED:
        if not manifest_path.is_file():
            raise ConfigError(
                f"Validated dataset {dataset_id} has no manifest and will not be regenerated."
            )
        return read_manifest(manifest_path)

    started = utc_now()
    placeholder = _manifest(
        resolved,
        dataset_id=dataset_id,
        status=STATUS_GENERATING,
        created_at=started,
        project_root=project_root,
        generation_seconds=0.0,
        validation_ok=False,
        validation_errors=(),
        statistical_warnings=(),
        fingerprints={},
        actual_counts=_EMPTY_COUNTS,
        actual_class_percent={},
        actual_fraud_typology_counts={},
        actual_suspicion_typology_counts={},
    )
    registry.record(placeholder)
    clock = time.perf_counter()
    try:
        published = _generate_into(resolved, dataset_dir, project_root)
        registry.record(
            _manifest(
                resolved,
                dataset_id=dataset_id,
                status=STATUS_VALIDATING,
                created_at=started,
                project_root=project_root,
                generation_seconds=0.0,
                validation_ok=False,
                validation_errors=(),
                statistical_warnings=(),
                fingerprints={},
                actual_counts=_EMPTY_COUNTS,
                actual_class_percent={},
                actual_fraud_typology_counts={},
                actual_suspicion_typology_counts={},
            )
        )
        assessed = _assess(published, resolved)
        findings, counts, class_percent, fraud_counts, suspicion_counts = assessed
        hard = [
            item
            for item in findings.warnings
            if item.startswith(("Label columns", "Duplicate"))
        ]
        if hard or counts["transactions"] != request_total(resolved):
            detail = "; ".join(hard) or "Generated row count did not match the request."
            raise DataValidationError(detail)
        fingerprints = _fingerprints(dataset_dir)
        manifest = _manifest(
            resolved,
            dataset_id=dataset_id,
            status=STATUS_VALIDATED,
            created_at=started,
            project_root=project_root,
            generation_seconds=round(time.perf_counter() - clock, 3),
            validation_ok=True,
            validation_errors=(),
            statistical_warnings=findings.warnings,
            fingerprints=fingerprints,
            actual_counts=counts,
            actual_class_percent=class_percent,
            actual_fraud_typology_counts=fraud_counts,
            actual_suspicion_typology_counts=suspicion_counts,
            summary=findings.summary,
        )
    except (ConfigError, DataValidationError, GenerationError, OSError) as exc:
        rejected = _manifest(
            resolved,
            dataset_id=dataset_id,
            status=STATUS_REJECTED,
            created_at=started,
            project_root=project_root,
            generation_seconds=round(time.perf_counter() - clock, 3),
            validation_ok=False,
            validation_errors=(str(exc),),
            statistical_warnings=(),
            fingerprints={},
            actual_counts=_EMPTY_COUNTS,
            actual_class_percent={},
            actual_fraud_typology_counts={},
            actual_suspicion_typology_counts={},
        )
        _publish_manifest(dataset_dir, rejected, summary=None)
        registry.record(rejected)
        raise
    _publish_manifest(dataset_dir, manifest, summary=findings.summary)
    registry.record(manifest)
    return manifest


def request_total(resolved: ResolvedGeneration) -> int:
    return resolved.n_legitimate + resolved.n_confirmed + resolved.n_suspected


def _generate_into(resolved: ResolvedGeneration, dataset_dir: Path, project_root: Path) -> Path:
    staging = dataset_dir / "staging"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    base = load_settings(project_root / "config" / "settings.yaml", project_root=project_root)
    request = resolved.request
    settings = Settings(
        institution=base.institution,
        currency=base.currency,
        simulation_end=base.simulation_end,
        seed=request.seed,
        profile=ProfileConfig(
            name="lab",
            n_customers=request.n_customers,
            n_legitimate=resolved.n_legitimate,
            n_confirmed_fraud=resolved.n_confirmed,
            n_suspected_activity=resolved.n_suspected,
            period_days=request.period_days,
            n_merchants=request.n_merchants,
            n_counterparties=request.n_counterparties,
        ),
        project_root=project_root,
        database_path=staging / "sentinel.db",
        csv_dir=staging / "csv",
    )
    generate_book(
        settings,
        write_csv=True,
        typology_counts=resolved.fraud_typology_counts,
        suspicion_counts=resolved.suspicion_typology_counts,
    )
    published_db = dataset_dir / "sentinel.db"
    if published_db.exists():
        published_db.unlink()
    shutil.move(settings.database_path, published_db)
    published_csv = dataset_dir / "csv"
    if published_csv.exists():
        shutil.rmtree(published_csv)
    shutil.move(settings.csv_dir, published_csv)
    shutil.rmtree(staging, ignore_errors=True)
    return published_db


def _assess(
    database_path: Path,
    resolved: ResolvedGeneration,
) -> tuple[object, dict[str, int], dict[str, float], dict[str, int], dict[str, int]]:
    engine = make_engine(database_path)
    frames = {name: pd.read_sql_table(name, engine) for name in _TABLES}
    engine.dispose()
    findings = assess_book(
        frames["transactions"],
        frames["fraud_labels"],
        accounts=frames["accounts"],
        customers=frames["customers"],
        devices=frames["devices"],
        events=frames["account_events"],
    )
    labels = frames["fraud_labels"]
    counts = {
        "transactions": int(len(frames["transactions"])),
        "legitimate": int((labels["label_role"] == "legitimate").sum()),
        "confirmed_fraud": int((labels["label_role"] == "confirmed_fraud").sum()),
        "suspected_activity": int((labels["label_role"] == "suspected_activity").sum()),
        "customers": int(len(frames["customers"])),
    }
    total = counts["transactions"] or 1
    class_percent = {
        key: round(100.0 * counts[key] / total, 4)
        for key in ("legitimate", "confirmed_fraud", "suspected_activity")
    }
    fraud_rows = labels["label_role"] == "confirmed_fraud"
    suspicion_rows = labels["label_role"] == "suspected_activity"
    fraud = labels.loc[fraud_rows, "fraud_typology"].dropna().astype(str)
    suspicion = labels.loc[suspicion_rows, "suspicion_type"].dropna().astype(str)
    fraud_counts = {key: int((fraud == key).sum()) for key in resolved.fraud_typology_counts}
    suspicion_counts = {
        key: int((suspicion == key).sum()) for key in resolved.suspicion_typology_counts
    }
    typology_mismatch = fraud_counts != resolved.fraud_typology_counts
    suspicion_mismatch = suspicion_counts != resolved.suspicion_typology_counts
    if typology_mismatch or suspicion_mismatch:
        raise DataValidationError("Generated typology counts do not match the allocation.")
    class_mismatch = counts["confirmed_fraud"] != resolved.n_confirmed
    class_mismatch = class_mismatch or counts["suspected_activity"] != resolved.n_suspected
    if class_mismatch:
        raise DataValidationError("Generated class counts do not match the allocation.")
    return findings, counts, class_percent, fraud_counts, suspicion_counts


def _manifest(
    resolved: ResolvedGeneration,
    *,
    dataset_id: str,
    status: str,
    created_at: str,
    project_root: Path,
    generation_seconds: float,
    validation_ok: bool,
    validation_errors: tuple[str, ...],
    statistical_warnings: tuple[str, ...],
    fingerprints: dict[str, str],
    actual_counts: dict[str, int],
    actual_class_percent: dict[str, float],
    actual_fraud_typology_counts: dict[str, int],
    actual_suspicion_typology_counts: dict[str, int],
    summary: dict[str, object] | None = None,
) -> DatasetManifest:
    request = resolved.request
    return DatasetManifest(
        dataset_id=dataset_id,
        name=request.name,
        purpose=request.purpose,
        status=status,
        created_at=created_at,
        seed=request.seed,
        generator_version=GENERATOR_VERSION,
        schema_version=SCHEMA_VERSION,
        git_commit=_git_commit(project_root),
        requested=_requested(resolved),
        actual_counts=actual_counts,
        actual_class_percent=actual_class_percent,
        actual_fraud_typology_counts=actual_fraud_typology_counts,
        actual_suspicion_typology_counts=actual_suspicion_typology_counts,
        generation_seconds=generation_seconds,
        validation_ok=validation_ok,
        validation_errors=validation_errors,
        statistical_warnings=statistical_warnings,
        known_limitations=KNOWN_LIMITATIONS,
        intended_use=request.description,
        fingerprints=fingerprints,
        parent_dataset_id=None,
        additional_training_records_excluded=request.additional_training_records,
    )


def _publish_manifest(
    dataset_dir: Path,
    manifest: DatasetManifest,
    *,
    summary: dict[str, object] | None,
) -> None:
    dataset_dir.mkdir(parents=True, exist_ok=True)
    manifest.write(dataset_dir / "manifest.json")
    report = {
        "dataset_id": manifest.dataset_id,
        "status": manifest.status,
        "requested": manifest.requested,
        "actual_counts": manifest.actual_counts,
        "actual_class_percent": manifest.actual_class_percent,
        "actual_fraud_typology_counts": manifest.actual_fraud_typology_counts,
        "actual_suspicion_typology_counts": manifest.actual_suspicion_typology_counts,
        "validation_ok": manifest.validation_ok,
        "validation_errors": list(manifest.validation_errors),
        "statistical_warnings": list(manifest.statistical_warnings),
        "statistical_summary": summary or {},
        "fingerprints": manifest.fingerprints,
        "known_limitations": list(manifest.known_limitations),
    }
    (dataset_dir / "quality_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (dataset_dir / "quality_report.md").write_text(_markdown(manifest, summary), encoding="utf-8")
    if manifest.status != STATUS_VALIDATED:
        for relative in ("sentinel.db", "csv", "staging"):
            path = dataset_dir / relative
            if path.is_dir():
                shutil.rmtree(path)
            elif path.exists():
                path.unlink()


def _markdown(manifest: DatasetManifest, summary: dict[str, object] | None) -> str:
    lines = [
        f"# {manifest.name}",
        "",
        f"Status: {manifest.status}",
        f"Purpose: {manifest.purpose}",
        f"Dataset id: {manifest.dataset_id}",
        f"Seed: {manifest.seed}",
        f"Generator: {manifest.generator_version}",
        f"Schema: {manifest.schema_version}",
        "",
        "## Counts",
        "",
    ]
    for key, value in sorted(manifest.actual_counts.items()):
        lines.append(f"- {key}: {value}")
    lines.extend(["", "## Validation", ""])
    lines.append("Passed." if manifest.validation_ok else "Rejected.")
    for error in manifest.validation_errors:
        lines.append(f"- {error}")
    if manifest.statistical_warnings:
        lines.extend(["", "## Statistical notes", ""])
        lines.extend(f"- {warning}" for warning in manifest.statistical_warnings)
    if summary and summary.get("representativeness"):
        lines.extend(["", str(summary["representativeness"])])
    lines.extend(["", "## Limitations", ""])
    lines.extend(f"- {item}" for item in manifest.known_limitations)
    lines.append("")
    return "\n".join(lines)


def _requested(resolved: ResolvedGeneration) -> dict[str, object]:
    request = resolved.request
    legitimate_percent = round(
        100.0 - request.confirmed_fraud_percent - request.suspicious_percent,
        4,
    )
    return {
        "n_transactions": request.n_transactions,
        "n_customers": request.n_customers,
        "period_days": request.period_days,
        "confirmed_fraud_percent": request.confirmed_fraud_percent,
        "suspicious_percent": request.suspicious_percent,
        "legitimate_percent": legitimate_percent,
        "fraud_typology_percent": request.fraud_typology_percent,
        "suspicion_typology_percent": request.suspicion_typology_percent,
        "allocated_legitimate": resolved.n_legitimate,
        "allocated_confirmed": resolved.n_confirmed,
        "allocated_suspected": resolved.n_suspected,
        "allocated_fraud_typology": resolved.fraud_typology_counts,
        "allocated_suspicion_typology": resolved.suspicion_typology_counts,
        "additional_training_records_excluded": request.additional_training_records,
    }


def _dataset_id(resolved: ResolvedGeneration) -> str:
    payload = {
        "generator_version": GENERATOR_VERSION,
        "schema_version": SCHEMA_VERSION,
        "requested": _requested(resolved),
        "name": resolved.request.name,
        "purpose": resolved.request.purpose,
        "description": resolved.request.description,
        "seed": resolved.request.seed,
        "n_merchants": resolved.request.n_merchants,
        "n_counterparties": resolved.request.n_counterparties,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _fingerprints(dataset_dir: Path) -> dict[str, str]:
    fingerprints: dict[str, str] = {}
    for name in ("transactions.csv", "fraud_labels.csv"):
        path = dataset_dir / "csv" / name
        fingerprints[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    database = dataset_dir / "sentinel.db"
    fingerprints["sentinel.db"] = hashlib.sha256(database.read_bytes()).hexdigest()
    return fingerprints


def _git_commit(project_root: Path) -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=project_root,
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return "unavailable"
    return result.stdout.strip() or "unavailable"


def _reject_baseline_target(project_root: Path, lab_root: Path, dataset_dir: Path) -> None:
    processed = (project_root / "data" / "processed").resolve()
    if dataset_dir == processed or processed in dataset_dir.parents or lab_root == processed:
        raise ConfigError("Lab datasets cannot be written into data/processed.")
    if processed in lab_root.parents:
        raise ConfigError("Lab root cannot sit inside data/processed.")
