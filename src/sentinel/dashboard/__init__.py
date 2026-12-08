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
    list_cases,
    load_alert_queue,
    load_case_workspace,
    load_fraud_analytics,
    load_model_performance,
    load_overview,
)

__all__ = [
    "add_case_note",
    "link_case_alert",
    "list_cases",
    "load_alert_queue",
    "load_case_workspace",
    "load_fraud_analytics",
    "load_model_performance",
    "load_overview",
    "open_alert_case",
    "transition_case",
]
