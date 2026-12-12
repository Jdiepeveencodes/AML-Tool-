"""Persistent index of lab datasets. A validated entry is not overwritten."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from sentinel.data.dataset_manifest import DatasetManifest, read_manifest
from sentinel.data.generation_config import PURPOSE_INDEPENDENT_HOLDOUT, PURPOSE_LOCKED_TEST
from sentinel.exceptions import ConfigError

LOCKED_PURPOSES = frozenset({PURPOSE_LOCKED_TEST, PURPOSE_INDEPENDENT_HOLDOUT})

STATUS_GENERATING = "GENERATING"
STATUS_VALIDATING = "VALIDATING"
STATUS_VALIDATED = "VALIDATED"
STATUS_REJECTED = "REJECTED"
STATUS_ARCHIVED = "ARCHIVED"
STATUSES: frozenset[str] = frozenset(
    {
        STATUS_GENERATING,
        STATUS_VALIDATING,
        STATUS_VALIDATED,
        STATUS_REJECTED,
        STATUS_ARCHIVED,
    }
)


class DatasetRegistry:
    """JSON registry stored beside the dataset directories."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.path = root / "registry.json"

    def get(self, dataset_id: str) -> dict[str, object] | None:
        return self._entries().get(dataset_id)

    def entries(self) -> dict[str, dict[str, object]]:
        return self._entries()

    def record(self, manifest: DatasetManifest) -> None:
        """Insert or replace an entry. Validated entries stay immutable."""
        if manifest.status not in STATUSES:
            raise ConfigError(f"Unknown dataset status '{manifest.status}'.")
        entries = self._entries()
        current = entries.get(manifest.dataset_id)
        protected = {STATUS_VALIDATED, STATUS_ARCHIVED}
        if current and current.get("status") in protected:
            dataset_status = current.get("status")
            raise ConfigError(
                f"Dataset {manifest.dataset_id} is {dataset_status} and cannot be overwritten. "
                "A different configuration creates a new dataset id."
            )
        entries[manifest.dataset_id] = {
            "dataset_id": manifest.dataset_id,
            "name": manifest.name,
            "purpose": manifest.purpose,
            "status": manifest.status,
            "created_at": manifest.created_at,
            "seed": manifest.seed,
            "generator_version": manifest.generator_version,
            "schema_version": manifest.schema_version,
        }
        self._write(entries)

    def archive(self, dataset_id: str) -> None:
        """Mark a validated dataset archived. Locked evaluation sets stay as they are."""
        entries = self._entries()
        current = entries.get(dataset_id)
        if current is None or current.get("status") != STATUS_VALIDATED:
            raise ConfigError("Only a validated dataset can be archived.")
        manifest_path = self.root / dataset_id / "manifest.json"
        if not manifest_path.is_file():
            raise ConfigError("Validated dataset is missing its manifest.")
        manifest = read_manifest(manifest_path)
        if manifest.purpose in LOCKED_PURPOSES:
            raise ConfigError(
                "Locked evaluation datasets cannot be archived, deleted, or used for training."
            )
        replace(manifest, status=STATUS_ARCHIVED).write(manifest_path)
        current["status"] = STATUS_ARCHIVED
        entries[dataset_id] = current
        self._write(entries)

    def _entries(self) -> dict[str, dict[str, object]]:
        if not self.path.is_file():
            return {}
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        entries = raw.get("datasets", {})
        if not isinstance(entries, dict):
            raise ConfigError("Dataset registry is missing a datasets object.")
        return {str(key): dict(value) for key, value in entries.items()}

    def _write(self, entries: dict[str, dict[str, object]]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        payload = {"datasets": entries}
        temporary = self.path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        temporary.replace(self.path)
