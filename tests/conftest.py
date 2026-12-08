"""Shared fixtures for Sentinel tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from sentinel.config import Settings, load_settings

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def project_root() -> Path:
    """Return the repository root."""
    return ROOT


def settings_for(root: Path, tmp_path: Path, profile: str = "test") -> Settings:
    """Load a profile and redirect its outputs into a temporary directory."""
    loaded = load_settings(root / "config" / "settings.yaml", profile=profile, project_root=root)
    return Settings(
        institution=loaded.institution,
        currency=loaded.currency,
        simulation_end=loaded.simulation_end,
        seed=loaded.seed,
        profile=loaded.profile,
        project_root=root,
        database_path=tmp_path / "sentinel.db",
        csv_dir=tmp_path / "csv",
    )
