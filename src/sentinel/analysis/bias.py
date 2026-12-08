"""Bias and proxy-risk accounting for the synthetic book.

These summaries are monitoring aids. They are not model inputs and they do not
authorize an adverse decision. Protected demographic attributes are not stored.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import pandas as pd
from sqlalchemy import text

from sentinel.config import Settings
from sentinel.database.session import make_engine
from sentinel.exceptions import AnalysisError
from sentinel.features.point_in_time import (
    DIAGNOSTIC_COLUMNS,
    FORBIDDEN_FEATURE_COLUMNS,
    MODEL_INPUT_COLUMNS,
    MODEL_NUMERIC,
    build_feature_frame,
)
from sentinel.ml.train import _binary_frame, load_modeling_frames


@dataclass(frozen=True)
class GroupRate:
    """Confirmed-fraud and diagnostic rates for one monitoring slice."""

    group: str
    key: str
    rows: int
    confirmed_fraud: int
    confirmed_rate: float
    geographic_inconsistency_rate: float


@dataclass(frozen=True)
class BiasAudit:
    """Measured proxy-risk summary for one synthetic book."""

    geographic_rate_legitimate: float
    geographic_rate_confirmed: float
    geographic_in_model_inputs: bool
    forbidden_columns_blocked: tuple[str, ...]
    model_input_columns: tuple[str, ...]
    diagnostic_columns: tuple[str, ...]
    by_region: tuple[GroupRate, ...]
    by_segment: tuple[GroupRate, ...]


def audit_proxy_risk(settings: Settings) -> BiasAudit:
    """Measure home-state mismatch concentration and segment/region base rates."""
    if not settings.database_path.is_file():
        raise AnalysisError(
            f"Database not found at {settings.database_path}. "
            "Generate the book before running a bias audit."
        )
    if "geographic_inconsistency" in MODEL_NUMERIC:
        raise AnalysisError(
            "geographic_inconsistency must stay out of MODEL_NUMERIC; "
            "it is a diagnostic flag only."
        )
    frames = load_modeling_frames(settings)
    features = build_feature_frame(
        frames["transactions"],
        frames["accounts"],
        frames["customers"],
        frames["devices"],
        frames["events"],
    )
    binary = _binary_frame(features, frames["labels"], frames["transactions"])
    geo = binary["geographic_inconsistency"].astype(int)
    y = binary["is_confirmed_fraud"].astype(int)
    engine = make_engine(settings.database_path)
    try:
        with engine.connect() as connection:
            customers = pd.read_sql(
                text("SELECT customer_id, region, segment FROM customers"),
                connection,
            )
            accounts = pd.read_sql(
                text("SELECT account_id, customer_id FROM accounts"),
                connection,
            )
    finally:
        engine.dispose()
    linked = (
        frames["transactions"][["transaction_id", "account_id"]]
        .merge(accounts, on="account_id", how="inner")
        .merge(customers, on="customer_id", how="inner")
    )
    joined = binary.merge(
        linked[["transaction_id", "region", "segment"]],
        on="transaction_id",
        how="inner",
        validate="one_to_one",
    )
    return BiasAudit(
        geographic_rate_legitimate=float(geo[y == 0].mean()) if (y == 0).any() else 0.0,
        geographic_rate_confirmed=float(geo[y == 1].mean()) if (y == 1).any() else 0.0,
        geographic_in_model_inputs=False,
        forbidden_columns_blocked=tuple(sorted(FORBIDDEN_FEATURE_COLUMNS)),
        model_input_columns=MODEL_INPUT_COLUMNS,
        diagnostic_columns=DIAGNOSTIC_COLUMNS,
        by_region=_group_rates(joined, "region"),
        by_segment=_group_rates(joined, "segment"),
    )


def audit_proxy_risk_dict(settings: Settings) -> dict[str, object]:
    """JSON-friendly form of :func:`audit_proxy_risk`."""
    audit = audit_proxy_risk(settings)
    payload = asdict(audit)
    payload["by_region"] = [asdict(row) for row in audit.by_region]
    payload["by_segment"] = [asdict(row) for row in audit.by_segment]
    return payload


def _group_rates(frame: pd.DataFrame, column: str) -> tuple[GroupRate, ...]:
    rows: list[GroupRate] = []
    for key, part in frame.groupby(column, sort=True):
        confirmed = int(part["is_confirmed_fraud"].sum())
        geo = float(part["geographic_inconsistency"].mean())
        rows.append(
            GroupRate(
                group=column,
                key=str(key),
                rows=int(len(part)),
                confirmed_fraud=confirmed,
                confirmed_rate=float(confirmed / len(part)) if len(part) else 0.0,
                geographic_inconsistency_rate=geo,
            )
        )
    return tuple(rows)

