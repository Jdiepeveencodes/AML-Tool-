"""Validated inputs for a lab dataset.

Counts are exact. Percentages that do not sum to 100 are rejected.
The baseline transaction count excludes additional training rows.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from sentinel.data.activity import COVERAGE_TYPES, overlap_copies
from sentinel.data.allocation import distribute_exact
from sentinel.data.constants import (
    LOCATIONS,
    MIN_LEGIT_PER_ACCOUNT,
    OVERLAP_PATTERNS,
    SUSPICION_ORDER,
    SUSPICION_WEIGHTS,
    TYPOLOGY_ORDER,
    TYPOLOGY_WEIGHTS,
)
from sentinel.exceptions import ConfigError

GENERATOR_VERSION = "lab-1.0.0"
SCHEMA_VERSION = "sentinel-book-1"

PURPOSE_BASELINE = "BASELINE"
PURPOSE_TRAINING_AUGMENTATION = "TRAINING_AUGMENTATION"
PURPOSE_VALIDATION = "VALIDATION"
PURPOSE_LOCKED_TEST = "LOCKED_TEST"
PURPOSE_INDEPENDENT_HOLDOUT = "INDEPENDENT_HOLDOUT"
PURPOSE_STRESS_TEST = "STRESS_TEST"
PURPOSE_DRIFT_TEST = "DRIFT_TEST"
PURPOSE_DEMONSTRATION = "DEMONSTRATION"
PURPOSES: frozenset[str] = frozenset(
    {
        PURPOSE_BASELINE,
        PURPOSE_TRAINING_AUGMENTATION,
        PURPOSE_VALIDATION,
        PURPOSE_LOCKED_TEST,
        PURPOSE_INDEPENDENT_HOLDOUT,
        PURPOSE_STRESS_TEST,
        PURPOSE_DRIFT_TEST,
        PURPOSE_DEMONSTRATION,
    }
)

MIN_TRANSACTIONS = 40
MAX_TRANSACTIONS = 100_000
MIN_CUSTOMERS = 5
MAX_CUSTOMERS = 5_000
MIN_PERIOD_DAYS = 30
MAX_PERIOD_DAYS = 90
MIN_MERCHANTS = 2 * len(LOCATIONS)
MAX_MERCHANTS = 400
MIN_COUNTERPARTIES = 40
MAX_COUNTERPARTIES = 800
MAX_CLASS_PERCENT = 20.0
MAX_ADDITIONAL_TRAINING_RECORDS = 2_000
PERCENT_DECIMALS = 4


@dataclass(frozen=True)
class GenerationRequest:
    """One dataset request. Optional simulator controls default to the verified book."""

    name: str
    description: str
    purpose: str
    seed: int
    n_transactions: int
    n_customers: int
    period_days: int
    confirmed_fraud_percent: float
    suspicious_percent: float
    fraud_typology_percent: dict[str, float]
    suspicion_typology_percent: dict[str, float]
    n_merchants: int = MIN_MERCHANTS
    n_counterparties: int = MIN_COUNTERPARTIES
    additional_training_records: int = 0
    unusual_legitimate_percent: float | None = None
    channel_percent: dict[str, float] | None = None
    missing_optional_percent: float | None = None
    drift_severity: float | None = None

    @staticmethod
    def baseline_mix() -> tuple[dict[str, float], dict[str, float]]:
        """Return the verified typology and suspicion mixes, as percentages."""
        return (
            _percent_map(TYPOLOGY_WEIGHTS, TYPOLOGY_ORDER),
            _percent_map(SUSPICION_WEIGHTS, SUSPICION_ORDER),
        )


@dataclass(frozen=True)
class ResolvedGeneration:
    """Exact integer plan derived from a request. Percentages are not rewritten."""

    request: GenerationRequest
    n_legitimate: int
    n_confirmed: int
    n_suspected: int
    fraud_typology_counts: dict[str, int]
    suspicion_typology_counts: dict[str, int]


def resolve_generation(request: GenerationRequest) -> ResolvedGeneration:
    """Validate a request and allocate exact class and typology counts."""
    _validate_identity(request)
    _reject_unsupported_overrides(request)
    _validate_bounds(request)
    legitimate_percent = _class_percents(request)
    n_legitimate, n_confirmed, n_suspected = _allocate_classes(
        request.n_transactions,
        legitimate_percent,
        request.confirmed_fraud_percent,
        request.suspicious_percent,
    )
    _validate_capacity(request, n_legitimate, n_confirmed, n_suspected)
    fraud_counts = _allocate_categories(
        n_confirmed,
        request.fraud_typology_percent,
        TYPOLOGY_ORDER,
        "fraud typology",
    )
    suspicion_counts = _allocate_categories(
        n_suspected,
        request.suspicion_typology_percent,
        SUSPICION_ORDER,
        "suspicion typology",
    )
    return ResolvedGeneration(
        request=request,
        n_legitimate=n_legitimate,
        n_confirmed=n_confirmed,
        n_suspected=n_suspected,
        fraud_typology_counts=fraud_counts,
        suspicion_typology_counts=suspicion_counts,
    )


def _validate_identity(request: GenerationRequest) -> None:
    if not request.name.strip():
        raise ConfigError("Dataset name is required.")
    if len(request.name) > 80:
        raise ConfigError("Dataset name must be 80 characters or fewer.")
    if not request.description.strip():
        raise ConfigError("Dataset description is required.")
    if request.purpose not in PURPOSES:
        known = ", ".join(sorted(PURPOSES))
        raise ConfigError(f"Unknown dataset purpose '{request.purpose}'. Known purposes: {known}")
    if request.purpose == PURPOSE_TRAINING_AUGMENTATION:
        raise ConfigError(
            "TRAINING_AUGMENTATION is recorded as a purpose, but this stage does not "
            "generate augmentation rows. Use the verified training path for those rows, "
            "and keep them out of the baseline book."
        )
    if type(request.seed) is not int or request.seed < 0 or request.seed > 2**31 - 1:
        raise ConfigError("Random seed must be an integer from 0 through 2147483647.")


def _reject_unsupported_overrides(request: GenerationRequest) -> None:
    if request.channel_percent is not None:
        raise ConfigError(
            "A custom channel mix is not applied. The verified simulator chooses channels "
            "from customer history and scenario type. Refusing to ignore the requested mix."
        )
    if request.missing_optional_percent is not None:
        raise ConfigError(
            "A custom missing-data rate is not applied. Optional device and merchant fields "
            "follow the verified simulator. Refusing to ignore the requested rate."
        )
    if request.drift_severity is not None:
        raise ConfigError(
            "Distribution drift severity is not applied in this stage. "
            "Refusing to ignore the requested severity."
        )
    if request.unusual_legitimate_percent is not None:
        raise ConfigError(
            "Unusual legitimate activity is produced by the overlap patterns "
            f"({', '.join(OVERLAP_PATTERNS)}), not by a prevalence percentage. "
            "Refusing to ignore the requested percentage."
        )


def _validate_bounds(request: GenerationRequest) -> None:
    _in_range("n_transactions", request.n_transactions, MIN_TRANSACTIONS, MAX_TRANSACTIONS)
    _in_range("n_customers", request.n_customers, MIN_CUSTOMERS, MAX_CUSTOMERS)
    _in_range("period_days", request.period_days, MIN_PERIOD_DAYS, MAX_PERIOD_DAYS)
    _in_range("n_merchants", request.n_merchants, MIN_MERCHANTS, MAX_MERCHANTS)
    _in_range("n_counterparties", request.n_counterparties, MIN_COUNTERPARTIES, MAX_COUNTERPARTIES)
    _percent("confirmed_fraud_percent", request.confirmed_fraud_percent, MAX_CLASS_PERCENT)
    _percent("suspicious_percent", request.suspicious_percent, MAX_CLASS_PERCENT)
    if type(request.additional_training_records) is not int:
        raise ConfigError("additional_training_records must be an integer.")
    _in_range(
        "additional_training_records",
        request.additional_training_records,
        0,
        MAX_ADDITIONAL_TRAINING_RECORDS,
    )
    _require_percent_map(request.fraud_typology_percent, TYPOLOGY_ORDER, "fraud typology")
    _require_percent_map(
        request.suspicion_typology_percent, SUSPICION_ORDER, "suspicion typology"
    )


def _class_percents(request: GenerationRequest) -> float:
    legitimate = 100.0 - request.confirmed_fraud_percent - request.suspicious_percent
    if legitimate <= 0:
        raise ConfigError(
            "Legitimate activity must remain after fraud and suspicious percentages are applied."
        )
    total = legitimate + request.confirmed_fraud_percent + request.suspicious_percent
    if abs(total - 100.0) > 10 ** (-PERCENT_DECIMALS):
        raise ConfigError(
            f"Class percentages sum to {total}, not 100. They were not adjusted."
        )
    return legitimate


def _allocate_classes(
    total: int,
    legitimate_percent: float,
    fraud_percent: float,
    suspicion_percent: float,
) -> tuple[int, int, int]:
    allocated = distribute_exact(total, [legitimate_percent, fraud_percent, suspicion_percent])
    if sum(allocated) != total:
        raise ConfigError("Class allocation did not reconcile to the baseline transaction count.")
    return allocated[0], allocated[1], allocated[2]


def _allocate_categories(
    total: int,
    percents: dict[str, float],
    order: tuple[str, ...],
    label: str,
) -> dict[str, int]:
    if total == 0:
        return dict.fromkeys(order, 0)
    weights = [float(percents[key]) for key in order]
    if any(weight < 0 for weight in weights):
        raise ConfigError(f"{label} percentages cannot be negative.")
    positive = [weight > 0 for weight in weights]
    if all(positive) and total >= len(order):
        extra = distribute_exact(total - len(order), weights)
        allocated = [1 + count for count in extra]
    elif all(positive) and total < len(order):
        raise ConfigError(
            f"{label} count {total} cannot cover all {len(order)} categories "
            "without changing the requested percentages."
        )
    else:
        if sum(weights) <= 0:
            raise ConfigError(f"{label} percentages must sum to a positive number.")
        allocated = distribute_exact(total, weights)
    if sum(allocated) != total:
        raise ConfigError(f"{label} allocation did not sum to {total}.")
    return {key: allocated[index] for index, key in enumerate(order)}


def _validate_capacity(
    request: GenerationRequest,
    n_legitimate: int,
    n_confirmed: int,
    n_suspected: int,
) -> None:
    if n_legitimate + n_confirmed + n_suspected != request.n_transactions:
        raise ConfigError("Allocated classes do not sum to the baseline transaction count.")
    if 0 < n_confirmed < len(COVERAGE_TYPES):
        raise ConfigError(
            "Confirmed fraud must be zero or at least "
            f"{len(COVERAGE_TYPES)} so every shared transaction type also occurs legitimately."
        )
    copies = overlap_copies(request.n_customers, n_confirmed)
    reserved = n_confirmed + n_suspected + len(OVERLAP_PATTERNS) * copies
    if request.n_customers < reserved:
        raise ConfigError(
            "Customer count cannot cover fraud accounts, suspicious accounts, "
            f"and {len(OVERLAP_PATTERNS)} overlap patterns ({reserved} customers required)."
        )
    if n_legitimate < request.n_customers * MIN_LEGIT_PER_ACCOUNT:
        raise ConfigError(
            "Each account needs at least "
            f"{MIN_LEGIT_PER_ACCOUNT} legitimate transactions before fraud or suspicion is added."
        )


def _percent_map(weights: dict[str, int], order: tuple[str, ...]) -> dict[str, float]:
    total = sum(weights[key] for key in order)
    return {key: round(100.0 * weights[key] / total, PERCENT_DECIMALS) for key in order}


def _require_percent_map(values: dict[str, float], order: tuple[str, ...], label: str) -> None:
    unknown = [key for key in values if key not in order]
    missing = [key for key in order if key not in values]
    if unknown or missing or len(values) != len(order):
        raise ConfigError(f"{label} percentages must include exactly: {', '.join(order)}.")
    for key in order:
        _percent(f"{label} {key}", float(values[key]), 100.0)
    total = float(sum(values[key] for key in order))
    if abs(total - 100.0) > 10 ** (-PERCENT_DECIMALS):
        raise ConfigError(f"{label} percentages sum to {total}, not 100. They were not adjusted.")


def _percent(name: str, value: float, upper: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ConfigError(f"{name} must be a finite number.")
    number = float(value)
    if number < 0 or number > upper:
        raise ConfigError(f"{name} must be from 0 through {upper}.")
    scaled = round(number, PERCENT_DECIMALS)
    if abs(scaled - number) > 10 ** (-(PERCENT_DECIMALS + 1)):
        raise ConfigError(f"{name} supports at most {PERCENT_DECIMALS} decimal places.")
    return scaled


def _in_range(name: str, value: int, lower: int, upper: int) -> None:
    if type(value) is not int or isinstance(value, bool):
        raise ConfigError(f"{name} must be an integer.")
    if value < lower or value > upper:
        raise ConfigError(f"{name} must be from {lower} through {upper}.")
