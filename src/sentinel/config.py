"""Load and validate ``config/settings.yaml``."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from sentinel.exceptions import ConfigError

REQUIRED_PROFILE_KEYS = (
    "n_customers",
    "n_legitimate",
    "n_confirmed_fraud",
    "n_suspected_activity",
    "period_days",
    "n_merchants",
    "n_counterparties",
)


@dataclass(frozen=True)
class ProfileConfig:
    """One simulation size. Counts are ground-truth row counts, not targets."""

    name: str
    n_customers: int
    n_legitimate: int
    n_confirmed_fraud: int
    n_suspected_activity: int
    period_days: int
    n_merchants: int
    n_counterparties: int

    @property
    def n_transactions(self) -> int:
        """Total transaction rows produced for this profile."""
        return self.n_legitimate + self.n_confirmed_fraud + self.n_suspected_activity


@dataclass(frozen=True)
class Settings:
    """Resolved runtime settings. Paths are absolute after loading."""

    institution: str
    currency: str
    simulation_end: datetime
    seed: int
    profile: ProfileConfig
    project_root: Path
    database_path: Path
    csv_dir: Path


def find_project_root(start: Path | None = None) -> Path:
    """Return the directory that contains ``config/settings.yaml``."""
    current = (start or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / "config" / "settings.yaml").is_file():
            return candidate
    raise ConfigError("Could not find config/settings.yaml. Run commands from the project root.")


def load_settings(
    config_path: Path | None = None,
    profile: str | None = None,
    project_root: Path | None = None,
) -> Settings:
    """Load settings and optionally override the active profile name."""
    root = project_root or find_project_root(Path.cwd())
    path = config_path or (root / "config" / "settings.yaml")
    if not path.is_file():
        raise ConfigError(f"Configuration file does not exist: {path}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"Configuration file is not valid YAML: {path}") from exc
    if not isinstance(raw, dict):
        raise ConfigError("Configuration root must be a mapping.")
    return _build_settings(raw, root, profile)


def _build_settings(raw: dict[str, Any], root: Path, profile_override: str | None) -> Settings:
    project = _mapping(raw, "project")
    random_block = _mapping(raw, "random")
    paths = _mapping(raw, "paths")
    profiles = _mapping(raw, "profiles")
    profile_name = profile_override or _string(raw, "active_profile")
    if profile_name not in profiles:
        known = ", ".join(sorted(str(name) for name in profiles))
        raise ConfigError(f"Unknown profile '{profile_name}'. Known profiles: {known}")
    profile_raw = profiles[profile_name]
    if not isinstance(profile_raw, dict):
        raise ConfigError(f"Profile '{profile_name}' must be a mapping.")
    profile = _profile(profile_name, profile_raw)
    currency = _string(project, "currency")
    if currency != "USD":
        raise ConfigError("Phase 1 only supports currency USD.")
    try:
        simulation_end = datetime.fromisoformat(_string(project, "simulation_end"))
    except ValueError as exc:
        raise ConfigError("project.simulation_end must be an ISO-8601 datetime.") from exc
    if simulation_end.tzinfo is not None:
        raise ConfigError("project.simulation_end must be timezone-naive UTC.")
    seed = _non_negative_int(random_block, "seed")
    database_path = _resolve_path(root, _string(paths, "database"))
    csv_dir = _resolve_path(root, _string(paths, "csv_dir"))
    return Settings(
        institution=_string(project, "institution"),
        currency=currency,
        simulation_end=simulation_end,
        seed=seed,
        profile=profile,
        project_root=root,
        database_path=database_path,
        csv_dir=csv_dir,
    )


def _profile(name: str, raw: dict[str, Any]) -> ProfileConfig:
    missing = [key for key in REQUIRED_PROFILE_KEYS if key not in raw]
    if missing:
        raise ConfigError(f"Profile '{name}' is missing keys: {', '.join(missing)}")
    values = {key: _non_negative_int(raw, key) for key in REQUIRED_PROFILE_KEYS}
    if values["n_customers"] < 1:
        raise ConfigError(f"Profile '{name}' needs at least one customer.")
    if values["n_confirmed_fraud"] < 1:
        raise ConfigError(f"Profile '{name}' needs at least one confirmed-fraud row.")
    if values["n_legitimate"] < 1:
        raise ConfigError(f"Profile '{name}' needs at least one legitimate row.")
    if values["period_days"] < 30:
        raise ConfigError(f"Profile '{name}' period_days must be at least 30.")
    if values["n_merchants"] < 1 or values["n_counterparties"] < 1:
        raise ConfigError(f"Profile '{name}' needs merchants and counterparties.")
    return ProfileConfig(name=name, **values)


def _resolve_path(root: Path, raw_path: str) -> Path:
    candidate = Path(raw_path)
    if candidate.is_absolute():
        raise ConfigError(f"Configuration paths must be relative to the project: {raw_path}")
    resolved = (root / candidate).resolve()
    root_resolved = root.resolve()
    if resolved != root_resolved and root_resolved not in resolved.parents:
        raise ConfigError(f"Configuration path escapes the project root: {raw_path}")
    return resolved


def _mapping(raw: dict[str, Any], key: str) -> dict[str, Any]:
    value = raw.get(key)
    if not isinstance(value, dict):
        raise ConfigError(f"Configuration key '{key}' must be a mapping.")
    return value


def _string(raw: dict[str, Any], key: str) -> str:
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"Configuration key '{key}' must be a non-empty string.")
    return value


def _non_negative_int(raw: dict[str, Any], key: str) -> int:
    value = raw.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ConfigError(f"Configuration key '{key}' must be a non-negative integer.")
    return value
