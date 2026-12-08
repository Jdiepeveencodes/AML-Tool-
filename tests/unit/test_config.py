"""Tests for settings loading."""

from __future__ import annotations

from pathlib import Path

import pytest

from sentinel.config import load_settings
from sentinel.exceptions import ConfigError


def test_baseline_profile_matches_the_phase_one_population(project_root: Path) -> None:
    settings = load_settings(
        project_root / "config" / "settings.yaml", profile="baseline", project_root=project_root
    )
    profile = settings.profile
    assert profile.n_customers == 5_000
    assert profile.n_legitimate == 99_500
    assert profile.n_confirmed_fraud == 500
    assert profile.n_suspected_activity == 0
    assert profile.n_transactions == 100_000
    assert profile.period_days == 90
    assert settings.currency == "USD"
    assert settings.seed == 42


def test_test_profile_is_smaller_and_includes_suspected_activity(project_root: Path) -> None:
    settings = load_settings(
        project_root / "config" / "settings.yaml", profile="test", project_root=project_root
    )
    assert settings.profile.n_transactions == 500
    assert settings.profile.n_confirmed_fraud == 24
    assert settings.profile.n_suspected_activity == 16


def test_unknown_profile_is_rejected(project_root: Path) -> None:
    with pytest.raises(ConfigError):
        load_settings(
            project_root / "config" / "settings.yaml", profile="missing", project_root=project_root
        )


def test_path_escape_is_rejected(tmp_path: Path) -> None:
    config = tmp_path / "settings.yaml"
    config.write_text(
        """
project:
  institution: Sentinel Community Bank
  currency: USD
  simulation_end: "2026-03-31T23:59:59"
random:
  seed: 1
active_profile: test
paths:
  database: ../outside.db
  csv_dir: data/synthetic
profiles:
  test:
    n_customers: 50
    n_legitimate: 460
    n_confirmed_fraud: 24
    n_suspected_activity: 16
    period_days: 90
    n_merchants: 120
    n_counterparties: 100
""",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError):
        load_settings(config, project_root=tmp_path)
