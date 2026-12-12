"""Provenance for one generated dataset. Metadata stays out of model inputs."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path


@dataclass(frozen=True)
class DatasetManifest:
    """Auditable description of one dataset version."""

    dataset_id: str
    name: str
    purpose: str
    status: str
    created_at: str
    seed: int
    generator_version: str
    schema_version: str
    git_commit: str
    requested: dict[str, object]
    actual_counts: dict[str, int]
    actual_class_percent: dict[str, float]
    actual_fraud_typology_counts: dict[str, int]
    actual_suspicion_typology_counts: dict[str, int]
    generation_seconds: float
    validation_ok: bool
    validation_errors: tuple[str, ...]
    statistical_warnings: tuple[str, ...]
    known_limitations: tuple[str, ...]
    intended_use: str
    fingerprints: dict[str, str]
    parent_dataset_id: str | None
    additional_training_records_excluded: int

    def to_dict(self) -> dict[str, object]:
        payload = {
            "dataset_id": self.dataset_id,
            "name": self.name,
            "purpose": self.purpose,
            "status": self.status,
            "created_at": self.created_at,
            "seed": self.seed,
            "generator_version": self.generator_version,
            "schema_version": self.schema_version,
            "git_commit": self.git_commit,
            "requested": self.requested,
            "actual_counts": self.actual_counts,
            "actual_class_percent": self.actual_class_percent,
            "actual_fraud_typology_counts": self.actual_fraud_typology_counts,
            "actual_suspicion_typology_counts": self.actual_suspicion_typology_counts,
            "generation_seconds": self.generation_seconds,
            "validation_ok": self.validation_ok,
            "validation_errors": list(self.validation_errors),
            "statistical_warnings": list(self.statistical_warnings),
            "known_limitations": list(self.known_limitations),
            "intended_use": self.intended_use,
            "fingerprints": self.fingerprints,
            "parent_dataset_id": self.parent_dataset_id,
            "additional_training_records_excluded": self.additional_training_records_excluded,
        }
        return payload

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n"
        path.write_text(payload, encoding="utf-8")


def read_manifest(path: Path) -> DatasetManifest:
    """Load a manifest written by ``DatasetManifest.write``."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    return DatasetManifest(
        dataset_id=str(raw["dataset_id"]),
        name=str(raw["name"]),
        purpose=str(raw["purpose"]),
        status=str(raw["status"]),
        created_at=str(raw["created_at"]),
        seed=int(raw["seed"]),
        generator_version=str(raw["generator_version"]),
        schema_version=str(raw["schema_version"]),
        git_commit=str(raw["git_commit"]),
        requested=dict(raw["requested"]),
        actual_counts={key: int(value) for key, value in raw["actual_counts"].items()},
        actual_class_percent={
            key: float(value) for key, value in raw["actual_class_percent"].items()
        },
        actual_fraud_typology_counts={
            key: int(value) for key, value in raw["actual_fraud_typology_counts"].items()
        },
        actual_suspicion_typology_counts={
            key: int(value) for key, value in raw["actual_suspicion_typology_counts"].items()
        },
        generation_seconds=float(raw["generation_seconds"]),
        validation_ok=bool(raw["validation_ok"]),
        validation_errors=tuple(raw["validation_errors"]),
        statistical_warnings=tuple(raw["statistical_warnings"]),
        known_limitations=tuple(raw["known_limitations"]),
        intended_use=str(raw["intended_use"]),
        fingerprints={key: str(value) for key, value in raw["fingerprints"].items()},
        parent_dataset_id=raw["parent_dataset_id"],
        additional_training_records_excluded=int(raw["additional_training_records_excluded"]),
    )


def utc_now() -> str:
    """Return a UTC timestamp that does not depend on the simulation clock."""
    return datetime.now(UTC).isoformat()
