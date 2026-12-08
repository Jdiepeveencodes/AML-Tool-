"""Ground-truth label construction.

Suspected activity is retained for investigation research and is excluded
from the binary confirmed-fraud population.
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd

from sentinel.data.constants import LABEL_CONFIRMED, LABEL_LEGITIMATE, LABEL_SOURCE_BASELINE

LABEL_COLUMNS = [
    "fraud_label_id",
    "transaction_id",
    "is_confirmed_fraud",
    "fraud_typology",
    "suspicion_type",
    "label_role",
    "label_source",
    "labeled_at",
]


def build_labels(transactions: pd.DataFrame, labeled_at: datetime) -> pd.DataFrame:
    """Build one fraud-label row per transaction draft.

    The draft frame must still carry ``label_role``, ``fraud_typology``, and
    ``suspicion_type``. Those columns are not part of the transaction table.
    """
    ordered = transactions.sort_values("transaction_id", kind="mergesort")
    rows: list[dict[str, object]] = []
    for label_id, row in enumerate(ordered.itertuples(index=False), start=1):
        role = str(row.label_role)
        typology = row.fraud_typology
        if typology is not None and not _missing(typology):
            typology_value: str | None = str(typology)
        else:
            typology_value = None
        rows.append(
            {
                "fraud_label_id": label_id,
                "transaction_id": int(row.transaction_id),
                "is_confirmed_fraud": 1 if role == LABEL_CONFIRMED else 0,
                "fraud_typology": typology_value,
                "suspicion_type": str(row.suspicion_type),
                "label_role": role,
                "label_source": LABEL_SOURCE_BASELINE,
                "labeled_at": labeled_at,
            }
        )
    return pd.DataFrame(rows, columns=LABEL_COLUMNS)


def binary_classification_labels(labels: pd.DataFrame) -> pd.DataFrame:
    """Return rows that have a confirmed-fraud ground truth.

    Suspected activity is omitted. It is neither a negative nor a positive
    example for the binary fraud model.
    """
    mask = labels["label_role"].isin([LABEL_LEGITIMATE, LABEL_CONFIRMED])
    return labels.loc[mask].reset_index(drop=True)


def _missing(value: object) -> bool:
    try:
        return bool(pd.isna(value))
    except TypeError:
        return False
