"""Operations-console queries and actions for the Streamlit presentation layer.

Presentation code in ``dashboard/`` may call this package. Business rules stay
here and in ``sentinel.investigations``.
"""

from sentinel.dashboard.actions import (
    add_case_note,
    link_case_alert,
    open_alert_case,
    transition_case,
)
from sentinel.dashboard.queries import (
    coerce_id_choice,
    filter_alert_frame,
    list_cases,
    load_alert_queue,
    load_case_workspace,
    load_fraud_analytics,
    load_model_performance,
    load_overview,
    lookup_alert,
    score_for_alert,
)

__all__ = [
    "add_case_note",
    "coerce_id_choice",
    "filter_alert_frame",
    "link_case_alert",
    "list_cases",
    "load_alert_queue",
    "load_case_workspace",
    "load_fraud_analytics",
    "load_model_performance",
    "load_overview",
    "lookup_alert",
    "open_alert_case",
    "score_for_alert",
    "transition_case",
]
