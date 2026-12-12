"""Form math for the synthetic data laboratory.

Sliders and the generation engine share this module. A preview count is the
same integer the engine would allocate. Controls the engine cannot apply are
reported as such and are not sent as if they changed the book.
"""

from __future__ import annotations

import json
import secrets
from dataclasses import dataclass, field, replace
from pathlib import Path

from sentinel.data.allocation import distribute_exact
from sentinel.data.constants import SUSPICION_ORDER, TYPOLOGY_ORDER
from sentinel.data.dataset_manifest import DatasetManifest
from sentinel.data.generation_config import (
    GENERATOR_VERSION,
    MAX_ADDITIONAL_TRAINING_RECORDS,
    MAX_CLASS_PERCENT,
    MAX_CUSTOMERS,
    MAX_PERIOD_DAYS,
    MAX_TRANSACTIONS,
    MIN_CUSTOMERS,
    MIN_PERIOD_DAYS,
    MIN_TRANSACTIONS,
    PERCENT_DECIMALS,
    PURPOSE_TRAINING_AUGMENTATION,
    PURPOSES,
    GenerationRequest,
    resolve_generation,
)
from sentinel.data.generation_engine import generate_dataset
from sentinel.exceptions import ConfigError

SELECTABLE_PURPOSES: tuple[str, ...] = tuple(
    sorted(PURPOSES - {PURPOSE_TRAINING_AUGMENTATION})
)

DEMO_TRANSACTION_CAP = 2_000
DEMO_CUSTOMER_CAP = 500
UI_TRANSACTION_STEP = 1_000
UI_CUSTOMER_STEP = 50
FRAUD_SLIDER_STEP = 0.1
FRAUD_NUMBER_STEP = 10 ** (-PERCENT_DECIMALS)

TYPOLOGY_LABELS: dict[str, str] = {
    "account_takeover": "Account takeover",
    "card_not_present": "Card-not-present fraud",
    "atm_fraud": "ATM fraud",
    "ach_fraud": "ACH fraud",
    "wire_transfer_fraud": "Wire transfer fraud",
    "elder_financial_exploitation": "Confirmed simulated financial exploitation",
    "mobile_deposit_fraud": "Mobile deposit fraud",
}
SUSPICION_LABELS: dict[str, str] = {
    "suspected_money_mule": "Suspected money mule activity",
    "suspected_money_laundering": "Suspected money laundering",
    "other_suspicious": "Other unresolved suspicion",
}
TYPOLOGY_DEFAULTS: dict[str, float] = {
    "account_takeover": 20.0,
    "card_not_present": 25.0,
    "atm_fraud": 10.0,
    "ach_fraud": 15.0,
    "wire_transfer_fraud": 10.0,
    "elder_financial_exploitation": 10.0,
    "mobile_deposit_fraud": 10.0,
}
SUSPICION_DEFAULTS: dict[str, float] = {
    "suspected_money_mule": 50.0,
    "suspected_money_laundering": 30.0,
    "other_suspicious": 20.0,
}

CLASS_EXPLANATION = (
    "Confirmed simulated fraud is a ground-truth label. "
    "Suspicious-only activity is unresolved and is not confirmed fraud. "
    "Unusual legitimate activity is ordinary behavior that can resemble fraud. "
    "The generator creates that overlap with its built-in patterns. "
    "A prevalence percentage is not allocated."
)

PRESET_NOTE = (
    "Presets are synthetic research assumptions. "
    "They are not measured banking-industry statistics."
)

HOST_LIMIT_NOTE = (
    "This environment generates at most "
    f"{MAX_TRANSACTIONS:,} baseline transactions, {MAX_CUSTOMERS:,} customers, "
    f"and {MAX_PERIOD_DAYS} days. A demonstration session generates at most "
    f"{DEMO_TRANSACTION_CAP:,} transactions and {DEMO_CUSTOMER_CAP:,} customers. "
    "One million transactions and 50,000 customers are outside this generator."
)


@dataclass(frozen=True)
class DistributionPanel:
    """Percents in manual mode, or relative weights in normalized mode."""

    mode: str = "manual"
    values: dict[str, float] = field(default_factory=dict)
    locked: dict[str, bool] = field(default_factory=dict)
    enabled: dict[str, bool] = field(default_factory=dict)


@dataclass(frozen=True)
class LabForm:
    """One laboratory configuration. Unusual, missing, and drift are not allocated."""

    name: str = "Research dataset"
    description: str = "Synthetic research book. It does not replace the demonstration baseline."
    purpose: str = "BASELINE"
    seed: int = 42
    n_transactions: int = DEMO_TRANSACTION_CAP
    n_customers: int = 200
    period_days: int = 90
    confirmed_fraud_percent: float = 0.5
    suspicious_percent: float = 1.0
    unusual_legitimate_percent: float = 5.0
    additional_training_records: int = 2_000
    missing_optional_percent: float = 0.0
    drift_severity: float = 0.0
    fraud: DistributionPanel = field(
        default_factory=lambda: _panel(TYPOLOGY_ORDER, TYPOLOGY_DEFAULTS)
    )
    suspicion: DistributionPanel = field(
        default_factory=lambda: _panel(SUSPICION_ORDER, SUSPICION_DEFAULTS)
    )


@dataclass(frozen=True)
class LabPreview:
    """Projected counts. Measured statistics come only from a finished dataset."""

    ok: bool
    message: str
    can_generate: bool
    block_reason: str
    n_transactions: int
    n_legitimate: int
    n_confirmed: int
    n_suspected: int
    fraud_counts: dict[str, int]
    suspicion_counts: dict[str, int]
    class_percent: dict[str, float]
    fraud_percent: dict[str, float]
    suspicion_percent: dict[str, float]
    additional_training_excluded: int
    unusual_legitimate_percent: float
    request: GenerationRequest | None


PRESETS: dict[str, dict[str, float] | None] = {
    "Custom Research": None,
    "Retail Banking Baseline": {
        "confirmed_fraud_percent": 0.5,
        "suspicious_percent": 1.0,
        "unusual_legitimate_percent": 5.0,
    },
    "Rare Event Detection": {
        "confirmed_fraud_percent": 0.1,
        "suspicious_percent": 0.5,
        "unusual_legitimate_percent": 10.0,
    },
    "Elevated Risk Environment": {
        "confirmed_fraud_percent": 2.0,
        "suspicious_percent": 3.0,
    },
    "Fraud Stress Test": {
        "confirmed_fraud_percent": 10.0,
        "suspicious_percent": 5.0,
    },
    "Extreme Stress Test": {
        "confirmed_fraud_percent": 20.0,
        "suspicious_percent": 10.0,
    },
}


def default_form() -> LabForm:
    return LabForm()


def apply_preset(form: LabForm, name: str) -> LabForm:
    """Apply the documented fields for one preset. Custom Research changes nothing."""
    if name not in PRESETS:
        raise ConfigError(f"Unknown preset '{name}'.")
    spec = PRESETS[name]
    if spec is None:
        return form
    return replace(form, **spec)


def reset_distributions(form: LabForm) -> LabForm:
    return replace(
        form,
        fraud=_panel(TYPOLOGY_ORDER, TYPOLOGY_DEFAULTS),
        suspicion=_panel(SUSPICION_ORDER, SUSPICION_DEFAULTS),
    )


def snap_control(value: float, *, minimum: float, maximum: float, step: float) -> float:
    """Snap a slider or numeric entry onto its step and clamp it."""
    if step <= 0:
        raise ConfigError("Control step must be positive.")
    steps = round((float(value) - minimum) / step)
    snapped = minimum + steps * step
    snapped = _quantize(snapped, step)
    snapped = min(maximum, max(minimum, snapped))
    if float(step).is_integer() and float(minimum).is_integer():
        return float(int(round(snapped)))
    return snapped


def _quantize(value: float, step: float) -> float:
    text = format(step, "f").rstrip("0").rstrip(".")
    places = len(text.split(".")[1]) if "." in text else 0
    return round(value, places)


def resolved_percents(
    panel: DistributionPanel,
    order: tuple[str, ...],
    label: str,
) -> dict[str, float]:
    """Return percentages that sum to 100, or raise when manual entry does not."""
    enabled = {key: panel.enabled.get(key, True) for key in order}
    values = {key: float(panel.values.get(key, 0.0)) for key in order}
    if panel.mode == "manual":
        raw = {key: values[key] if enabled[key] else 0.0 for key in order}
        total = sum(raw.values())
        if abs(total - 100.0) > 10 ** (-PERCENT_DECIMALS):
            raise ConfigError(
                f"{label} percentages sum to {round(total, 4)}, not 100. "
                "They were not changed."
            )
        return raw
    if panel.mode != "normalized":
        raise ConfigError(f"Unknown allocation mode '{panel.mode}'.")
    return _normalize(values, panel.locked, enabled, order, label)


def build_preview(form: LabForm, *, demo: bool) -> LabPreview:
    """Project exact counts without generating rows."""
    empty = _empty_preview(form)
    try:
        fraud_percent = resolved_percents(form.fraud, TYPOLOGY_ORDER, "Fraud typology")
        suspicion_percent = resolved_percents(
            form.suspicion, SUSPICION_ORDER, "Suspicious activity"
        )
        _reject_unapplied_controls(form)
        request = _request(form, fraud_percent, suspicion_percent)
        resolved = resolve_generation(request)
    except ConfigError as exc:
        return replace(empty, ok=False, can_generate=False, message=str(exc), block_reason=str(exc))
    class_percent = {
        "legitimate": round(100.0 - form.confirmed_fraud_percent - form.suspicious_percent, 4),
        "confirmed_fraud": form.confirmed_fraud_percent,
        "suspicious_only": form.suspicious_percent,
    }
    preview = LabPreview(
        ok=True,
        message="Projected from the deterministic allocator. No dataset has been generated.",
        can_generate=True,
        block_reason="",
        n_transactions=form.n_transactions,
        n_legitimate=resolved.n_legitimate,
        n_confirmed=resolved.n_confirmed,
        n_suspected=resolved.n_suspected,
        fraud_counts=resolved.fraud_typology_counts,
        suspicion_counts=resolved.suspicion_typology_counts,
        class_percent=class_percent,
        fraud_percent=fraud_percent,
        suspicion_percent=suspicion_percent,
        additional_training_excluded=form.additional_training_records,
        unusual_legitimate_percent=form.unusual_legitimate_percent,
        request=request,
    )
    return _apply_session_cap(preview, form, demo=demo)


def run_generation(
    form: LabForm,
    *,
    lab_root: Path,
    project_root: Path,
    demo: bool,
) -> DatasetManifest:
    """Generate only when the preview says the configuration is allowed."""
    preview = build_preview(form, demo=demo)
    if not preview.can_generate or preview.request is None:
        raise ConfigError(preview.block_reason or preview.message)
    return generate_dataset(preview.request, lab_root=lab_root, project_root=project_root)


def lab_storage(project_root: Path, *, demo: bool, session_id: str) -> Path:
    """Return session-scoped lab storage that is not the demonstration book."""
    token = "".join(character for character in session_id if character.isalnum())
    if not token:
        raise ConfigError("A session id is required for laboratory storage.")
    folder = "lab-sessions" if demo else "lab"
    root = (project_root / "data" / folder / token).resolve()
    processed = (project_root / "data" / "processed").resolve()
    if root == processed or processed in root.parents:
        raise ConfigError("Laboratory storage cannot use the demonstration database directory.")
    return root


def form_to_payload(form: LabForm) -> dict[str, object]:
    return {
        "generator_version": GENERATOR_VERSION,
        "name": form.name,
        "description": form.description,
        "purpose": form.purpose,
        "seed": form.seed,
        "n_transactions": form.n_transactions,
        "n_customers": form.n_customers,
        "period_days": form.period_days,
        "confirmed_fraud_percent": form.confirmed_fraud_percent,
        "suspicious_percent": form.suspicious_percent,
        "unusual_legitimate_percent": form.unusual_legitimate_percent,
        "additional_training_records": form.additional_training_records,
        "missing_optional_percent": form.missing_optional_percent,
        "drift_severity": form.drift_severity,
        "fraud": _panel_payload(form.fraud),
        "suspicion": _panel_payload(form.suspicion),
        "disclaimer": "Synthetic research configuration. Not a customer extract.",
    }


def form_from_payload(payload: object) -> tuple[LabForm, str]:
    """Validate an imported configuration. A version mismatch is a warning."""
    if not isinstance(payload, dict):
        raise ConfigError("Configuration import must be a JSON object.")
    for key in ("seed", "n_transactions", "n_customers", "period_days"):
        if type(payload.get(key)) is not int:
            raise ConfigError(f"Configuration field {key} must be an integer.")
    extra = payload.get("additional_training_records", 0)
    if "additional_training_records" in payload and type(extra) is not int:
        raise ConfigError("additional_training_records must be an integer.")
    try:
        form = LabForm(
            name=str(payload["name"]),
            description=str(payload["description"]),
            purpose=str(payload["purpose"]),
            seed=int(payload["seed"]),
            n_transactions=int(payload["n_transactions"]),
            n_customers=int(payload["n_customers"]),
            period_days=int(payload["period_days"]),
            confirmed_fraud_percent=float(payload["confirmed_fraud_percent"]),
            suspicious_percent=float(payload["suspicious_percent"]),
            unusual_legitimate_percent=float(payload.get("unusual_legitimate_percent", 5.0)),
            additional_training_records=int(payload.get("additional_training_records", 0)),
            missing_optional_percent=float(payload.get("missing_optional_percent", 0.0)),
            drift_severity=float(payload.get("drift_severity", 0.0)),
            fraud=_panel_from_payload(payload["fraud"], TYPOLOGY_ORDER),
            suspicion=_panel_from_payload(payload["suspicion"], SUSPICION_ORDER),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ConfigError("Configuration import is missing a required field.") from exc
    if form.purpose == PURPOSE_TRAINING_AUGMENTATION:
        raise ConfigError("Training augmentation is not a laboratory generation purpose.")
    if form.purpose not in PURPOSES:
        raise ConfigError(f"Unknown dataset purpose '{form.purpose}'.")
    warning = version_warning(str(payload.get("generator_version", GENERATOR_VERSION)))
    _reject_unapplied_controls(form)
    resolved_percents(form.fraud, TYPOLOGY_ORDER, "Fraud typology")
    resolved_percents(form.suspicion, SUSPICION_ORDER, "Suspicious activity")
    if form.seed < 0 or form.seed > 2**31 - 1:
        raise ConfigError("Random seed must be an integer from 0 through 2147483647.")
    return form, warning


def form_from_manifest(manifest: DatasetManifest) -> tuple[LabForm, str]:
    """Rebuild a laboratory form from a stored dataset request."""
    requested = manifest.requested
    fraud_percent = requested.get("fraud_typology_percent")
    suspicion_percent = requested.get("suspicion_typology_percent")
    if not isinstance(fraud_percent, dict) or not isinstance(suspicion_percent, dict):
        raise ConfigError("Stored dataset request has no typology percentages.")
    form = LabForm(
        name=manifest.name,
        description=manifest.intended_use or manifest.name,
        purpose=manifest.purpose,
        seed=manifest.seed,
        n_transactions=int(requested["n_transactions"]),
        n_customers=int(requested["n_customers"]),
        period_days=int(requested["period_days"]),
        confirmed_fraud_percent=float(requested["confirmed_fraud_percent"]),
        suspicious_percent=float(requested["suspicious_percent"]),
        additional_training_records=int(requested.get("additional_training_records_excluded", 0)),
        fraud=_panel_from_payload(
            {"mode": "manual", "values": fraud_percent, "locked": {}, "enabled": {}},
            TYPOLOGY_ORDER,
        ),
        suspicion=_panel_from_payload(
            {"mode": "manual", "values": suspicion_percent, "locked": {}, "enabled": {}},
            SUSPICION_ORDER,
        ),
    )
    return form, version_warning(manifest.generator_version)


def version_warning(version: str) -> str:
    if version == GENERATOR_VERSION:
        return ""
    return (
        f"Generator version {version} differs from the current {GENERATOR_VERSION}. "
        "Review the configuration before generating."
    )


def new_seed() -> int:
    return secrets.randbelow(2**31)


def save_named_config(lab_root: Path, form: LabForm) -> Path:
    slug = "".join(character if character.isalnum() else "-" for character in form.name.lower())
    slug = slug.strip("-") or "configuration"
    path = lab_root / "saved" / f"{slug}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(form_to_payload(form), indent=2, sort_keys=True) + "\n"
    path.write_text(payload, encoding="utf-8")
    return path


def validation_outcome(validation_ok: bool, warnings: tuple[str, ...] | list[str]) -> str:
    if not validation_ok:
        return "FAIL"
    if warnings:
        return "PASS WITH WARNINGS"
    return "PASS"


def training_eligible(purpose: str, status: str, outcome: str) -> bool:
    """Locked and failed datasets stay out of any future training action."""
    if purpose in {PURPOSE_TRAINING_AUGMENTATION}:
        return False
    from sentinel.data.dataset_registry import LOCKED_PURPOSES

    if purpose in LOCKED_PURPOSES:
        return False
    return status == "VALIDATED" and outcome in {"PASS", "PASS WITH WARNINGS"}


def _request(
    form: LabForm,
    fraud_percent: dict[str, float],
    suspicion_percent: dict[str, float],
) -> GenerationRequest:
    merchants = 44 if form.n_customers <= 500 else min(400, max(44, form.n_customers // 10))
    counterparties = 40 if form.n_customers <= 200 else min(800, max(40, form.n_customers // 5))
    return GenerationRequest(
        name=form.name,
        description=form.description,
        purpose=form.purpose,
        seed=form.seed,
        n_transactions=form.n_transactions,
        n_customers=form.n_customers,
        period_days=form.period_days,
        confirmed_fraud_percent=form.confirmed_fraud_percent,
        suspicious_percent=form.suspicious_percent,
        fraud_typology_percent=fraud_percent,
        suspicion_typology_percent=suspicion_percent,
        n_merchants=merchants,
        n_counterparties=counterparties,
        additional_training_records=form.additional_training_records,
    )


def _reject_unapplied_controls(form: LabForm) -> None:
    if form.missing_optional_percent != 0:
        raise ConfigError(
            "A custom missing-data rate is not applied by this generator. Set it back to 0%."
        )
    if form.drift_severity != 0:
        raise ConfigError(
            "Distribution drift is not applied by this generator. Set severity back to 0%."
        )
    if form.n_transactions > MAX_TRANSACTIONS or form.n_customers > MAX_CUSTOMERS:
        raise ConfigError(HOST_LIMIT_NOTE)
    if form.period_days > MAX_PERIOD_DAYS or form.period_days < MIN_PERIOD_DAYS:
        raise ConfigError(
            f"Simulation duration must be from {MIN_PERIOD_DAYS} through {MAX_PERIOD_DAYS} days."
        )
    if form.n_transactions < MIN_TRANSACTIONS or form.n_customers < MIN_CUSTOMERS:
        raise ConfigError("Dataset size is below the generator minimum.")
    if form.additional_training_records > MAX_ADDITIONAL_TRAINING_RECORDS:
        raise ConfigError(
            "Additional training examples are excluded from the baseline book and "
            f"cannot exceed {MAX_ADDITIONAL_TRAINING_RECORDS:,} in this generator."
        )
    if not 0 <= form.confirmed_fraud_percent <= MAX_CLASS_PERCENT:
        raise ConfigError("Confirmed fraud prevalence must be from 0% through 20%.")
    if not 0 <= form.suspicious_percent <= MAX_CLASS_PERCENT:
        raise ConfigError("Suspicious-only prevalence must be from 0% through 20%.")
    if not 0 <= form.unusual_legitimate_percent <= 30:
        raise ConfigError("Unusual legitimate activity must be from 0% through 30%.")


def _apply_session_cap(preview: LabPreview, form: LabForm, *, demo: bool) -> LabPreview:
    if not demo:
        return preview
    if form.n_transactions > DEMO_TRANSACTION_CAP or form.n_customers > DEMO_CUSTOMER_CAP:
        reason = (
            "This demonstration session generates at most "
            f"{DEMO_TRANSACTION_CAP:,} transactions and {DEMO_CUSTOMER_CAP:,} customers. "
            "The projection is still shown. Lower the size to generate."
        )
        return replace(preview, can_generate=False, block_reason=reason)
    return preview


def _normalize(
    values: dict[str, float],
    locked: dict[str, bool],
    enabled: dict[str, bool],
    order: tuple[str, ...],
    label: str,
) -> dict[str, float]:
    active = [key for key in order if enabled[key]]
    locked_sum = sum(values[key] for key in active if locked.get(key, False))
    if locked_sum > 100:
        raise ConfigError(f"Locked {label.lower()} percentages exceed 100.")
    unlocked = [key for key in active if not locked.get(key, False)]
    remainder = 100.0 - locked_sum
    weights = [max(values[key], 0.0) for key in unlocked]
    if unlocked and sum(weights) <= 0:
        raise ConfigError(f"Unlocked {label.lower()} weights must be positive.")
    if not unlocked and abs(locked_sum - 100.0) > 10 ** (-PERCENT_DECIMALS):
        raise ConfigError(f"Locked {label.lower()} percentages sum to {locked_sum}, not 100.")
    units = 10 ** PERCENT_DECIMALS
    target = int(round(remainder * units))
    shares = distribute_exact(target, weights) if unlocked else []
    out: dict[str, float] = {}
    cursor = 0
    for key in order:
        if not enabled[key]:
            out[key] = 0.0
        elif locked.get(key, False):
            out[key] = values[key]
        else:
            out[key] = shares[cursor] / units
            cursor += 1
    return out


def _panel(order: tuple[str, ...], defaults: dict[str, float]) -> DistributionPanel:
    return DistributionPanel(
        mode="manual",
        values={key: defaults[key] for key in order},
        locked={key: False for key in order},
        enabled={key: True for key in order},
    )


def _panel_payload(panel: DistributionPanel) -> dict[str, object]:
    return {
        "mode": panel.mode,
        "values": panel.values,
        "locked": panel.locked,
        "enabled": panel.enabled,
    }


def _panel_from_payload(raw: object, order: tuple[str, ...]) -> DistributionPanel:
    if not isinstance(raw, dict):
        raise ConfigError("A distribution panel must be an object.")
    values = raw.get("values")
    if not isinstance(values, dict):
        raise ConfigError("A distribution panel needs values.")
    locked = raw.get("locked", {})
    enabled = raw.get("enabled", {})
    return DistributionPanel(
        mode=str(raw.get("mode", "manual")),
        values={key: float(values[key]) for key in order},
        locked={key: bool(locked.get(key, False)) for key in order},
        enabled={key: bool(enabled.get(key, True)) for key in order},
    )


def _empty_preview(form: LabForm) -> LabPreview:
    return LabPreview(
        ok=False,
        message="",
        can_generate=False,
        block_reason="",
        n_transactions=form.n_transactions,
        n_legitimate=0,
        n_confirmed=0,
        n_suspected=0,
        fraud_counts={},
        suspicion_counts={},
        class_percent={},
        fraud_percent={},
        suspicion_percent={},
        additional_training_excluded=form.additional_training_records,
        unusual_legitimate_percent=form.unusual_legitimate_percent,
        request=None,
    )


def load_json_config(text: str) -> tuple[LabForm, str]:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigError("Configuration import is not valid JSON.") from exc
    return form_from_payload(payload)


def stage_label(*, preview_ok: bool, can_generate: bool, status: str | None) -> str:
    """Name the current workflow stage in words."""
    if status == "VALIDATED":
        current = "REGISTER DATASET"
    elif status == "REJECTED":
        current = "VALIDATE DATASET"
    elif status in {"GENERATING", "VALIDATING"}:
        current = "GENERATE"
    elif can_generate:
        current = "VALIDATE CONFIGURATION"
    elif preview_ok:
        current = "PREVIEW"
    else:
        current = "CONFIGURE"
    steps = (
        "CONFIGURE → PREVIEW → VALIDATE CONFIGURATION → "
        "GENERATE → VALIDATE DATASET → REGISTER DATASET"
    )
    return f"{steps}. Current stage: {current}."
