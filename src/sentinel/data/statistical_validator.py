"""Summaries that flag simulation artifacts without claiming real-world fit."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from sentinel.data.constants import LABEL_CONFIRMED, LABEL_LEGITIMATE, LABEL_SUSPECTED
from sentinel.data.indicators import behavioral_indicators
from sentinel.data.labels import LABEL_COLUMNS

LEAKAGE_COLUMNS = set(LABEL_COLUMNS) - {"transaction_id"}


@dataclass(frozen=True)
class StatisticalFindings:
    """Warnings are investigation notes. They do not by themselves corrupt the ledger."""

    warnings: tuple[str, ...]
    summary: dict[str, object]


def assess_book(
    transactions: pd.DataFrame,
    labels: pd.DataFrame,
    *,
    accounts: pd.DataFrame | None = None,
    customers: pd.DataFrame | None = None,
    devices: pd.DataFrame | None = None,
    events: pd.DataFrame | None = None,
) -> StatisticalFindings:
    """Summarize a generated book and flag deterministic label proxies."""
    warnings: list[str] = []
    leaked = sorted(LEAKAGE_COLUMNS.intersection(transactions.columns))
    if leaked:
        warnings.append(f"Label columns are present on transactions: {', '.join(leaked)}")
    duplicates = transactions["transaction_id"].duplicated().sum() if len(transactions) else 0
    duplicate_ids = int(duplicates)
    if duplicate_ids:
        warnings.append(f"Duplicate transaction ids: {duplicate_ids}")
    class_counts = {
        role: int((labels["label_role"] == role).sum())
        for role in (LABEL_LEGITIMATE, LABEL_CONFIRMED, LABEL_SUSPECTED)
    }
    confirmed = labels["label_role"] == LABEL_CONFIRMED
    typology_counts = _value_counts(labels.loc[confirmed, "fraud_typology"])
    suspicion_counts = _value_counts(
        labels.loc[labels["label_role"] == LABEL_SUSPECTED, "suspicion_type"]
    )
    missing = {
        column: _missing_share(transactions[column])
        for column in ("device_id", "merchant_id", "counterparty_id", "decline_reason")
        if column in transactions.columns
    }
    amounts = _amount_summary(transactions, labels)
    warnings.extend(_proxy_warnings(transactions, labels))
    overlap = _legitimate_overlap(transactions, labels, accounts, customers, devices, events)
    if class_counts[LABEL_LEGITIMATE] and overlap is not None and not any(overlap.values()):
        warnings.append("No legitimate row shows an overlap-pattern indicator.")
    summary = {
        "class_counts": class_counts,
        "fraud_typology_counts": typology_counts,
        "suspicion_typology_counts": suspicion_counts,
        "missing_share": missing,
        "amount_cents": amounts,
        "legitimate_overlap_indicators": overlap,
        "representativeness": (
            "No external benchmark is attached. These figures describe the simulation only."
        ),
    }
    return StatisticalFindings(warnings=tuple(warnings), summary=summary)


def _proxy_warnings(transactions: pd.DataFrame, labels: pd.DataFrame) -> list[str]:
    confirmed = int((labels["label_role"] == LABEL_CONFIRMED).sum())
    legitimate = int((labels["label_role"] == LABEL_LEGITIMATE).sum())
    if confirmed == 0 or legitimate == 0:
        return []
    merged = transactions.merge(labels[["transaction_id", "label_role"]], on="transaction_id")
    warnings: list[str] = []
    for column in ("channel", "transaction_type", "transaction_status", "decline_reason"):
        if column not in merged.columns:
            continue
        for value, group in merged.groupby(merged[column].astype(str), dropna=False):
            fraud_rows = int((group["label_role"] == LABEL_CONFIRMED).sum())
            legit_rows = int((group["label_role"] == LABEL_LEGITIMATE).sum())
            if fraud_rows == confirmed and legit_rows == 0:
                warnings.append(
                    f"{column}={value} is on every confirmed-fraud row and on no legitimate row."
                )
    return warnings


def _legitimate_overlap(
    transactions: pd.DataFrame,
    labels: pd.DataFrame,
    accounts: pd.DataFrame | None,
    customers: pd.DataFrame | None,
    devices: pd.DataFrame | None,
    events: pd.DataFrame | None,
) -> dict[str, int] | None:
    if accounts is None or customers is None or devices is None or events is None:
        return None
    indicators = behavioral_indicators(transactions, accounts, customers, devices, events)
    merged = indicators.merge(labels[["transaction_id", "label_role"]], on="transaction_id")
    legitimate = merged[merged["label_role"] == LABEL_LEGITIMATE]
    return {
        column: int(legitimate[column].sum())
        for column in indicators.columns
        if column != "transaction_id"
    }


def _amount_summary(transactions: pd.DataFrame, labels: pd.DataFrame) -> dict[str, dict[str, int]]:
    merged = transactions.merge(labels[["transaction_id", "label_role"]], on="transaction_id")
    summary: dict[str, dict[str, int]] = {}
    for role, group in merged.groupby("label_role"):
        amounts = group["amount_cents"].astype(int)
        summary[str(role)] = {
            "rows": int(len(amounts)),
            "min_cents": int(amounts.min()) if len(amounts) else 0,
            "median_cents": int(amounts.median()) if len(amounts) else 0,
            "max_cents": int(amounts.max()) if len(amounts) else 0,
        }
    return summary


def _value_counts(series: pd.Series) -> dict[str, int]:
    cleaned = series.dropna().astype(str)
    cleaned = cleaned[cleaned != ""]
    if cleaned.empty:
        return {}
    return {str(key): int(value) for key, value in cleaned.value_counts().sort_index().items()}


def _missing_share(series: pd.Series) -> float:
    if len(series) == 0:
        return 0.0
    return round(float(series.isna().mean()), 4)
