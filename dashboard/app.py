"""Sentinel financial-crimes operations console.

Educational Streamlit presentation for the fictional Sentinel Community Bank.
Business rules live in ``src/sentinel``. This module only renders measured
figures and collects investigator input.
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from sentinel.config import load_settings
from sentinel.dashboard.actions import (
    add_case_note,
    link_case_alert,
    open_alert_case,
    transition_case,
)
from sentinel.dashboard.charts import (
    activity_heatmap_figure,
    channel_share_figure,
    daily_activity_figure,
    model_metric_figure,
    reason_counts_figure,
    typology_figure,
)
from sentinel.dashboard.queries import (
    list_cases,
    load_alert_queue,
    load_case_workspace,
    load_fraud_analytics,
    load_model_performance,
    load_overview,
)
from sentinel.exceptions import DashboardError
from sentinel.investigations.workflow import DISPOSITIONS, TRANSITIONS

PAGES = (
    "Executive overview",
    "Alert queue",
    "Investigation workspace",
    "Fraud analytics",
    "Model performance",
)

STATUS_OPTIONS = sorted({destination for _source, destination in TRANSITIONS})


def main() -> None:
    """Launch the operations console."""
    st.set_page_config(
        page_title="Sentinel operations console",
        page_icon="S",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    _inject_style()
    settings = load_settings(profile=st.session_state.get("profile", "baseline"))
    with st.sidebar:
        st.markdown("### SENTINEL")
        st.caption("Financial crimes intelligence · demo environment")
        page = st.radio("Console pages", PAGES, label_visibility="collapsed")
        profile = st.selectbox("Profile", options=["baseline", "test"], index=0)
        st.session_state["profile"] = profile
        settings = load_settings(profile=profile)
        actor = st.text_input("Investigator id", value="investigator-demo", max_chars=80)
        st.caption("Synthetic book. Not production banking software.")
        st.caption(f"Database: `{settings.database_path.name}`")

    st.markdown(
        '<p class="banner">Educational simulation · measured figures only · '
        "no SAR filing or account restriction</p>",
        unsafe_allow_html=True,
    )

    try:
        if page == "Executive overview":
            _render_overview(settings)
        elif page == "Alert queue":
            _render_queue(settings, actor)
        elif page == "Investigation workspace":
            _render_investigations(settings, actor)
        elif page == "Fraud analytics":
            _render_analytics(settings)
        else:
            _render_model(settings)
    except DashboardError as exc:
        st.error(str(exc))


def _render_overview(settings) -> None:
    snapshot = load_overview(settings)
    st.title("Fraud operations overview")
    st.caption(
        f"Measured book · confirmed share of binary population "
        f"{snapshot.confirmed_share_percent}% · "
        f"{snapshot.confirmed_fraud:,} confirmed / "
        f"{snapshot.transaction_count:,} transactions"
    )
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Transactions monitored", f"{snapshot.transaction_count:,}")
    c2.metric("Open alerts", f"{snapshot.open_alerts:,}")
    c3.metric("Open investigations", f"{snapshot.open_investigations:,}")
    c4.metric("Alerted value", _money(snapshot.alerted_value_cents))
    left, right = st.columns((1.5, 1))
    with left:
        st.plotly_chart(
            daily_activity_figure(snapshot.daily_activity),
            use_container_width=True,
        )
        st.caption("Daily transaction counts with confirmed-fraud counts on the right axis.")
        st.dataframe(snapshot.daily_activity, use_container_width=True, hide_index=True)
    with right:
        st.subheader("Priority alert queue")
        st.caption("Sorted by evidence points, then classifier score. Scores are uncalibrated.")
        if snapshot.priority_alerts.empty:
            st.info("No open alerts. Run the Phase 4 queue after training.")
        else:
            st.dataframe(
                _format_alert_table(snapshot.priority_alerts),
                use_container_width=True,
                hide_index=True,
            )


def _render_queue(settings, actor: str) -> None:
    snapshot = load_alert_queue(settings)
    st.title("Alert queue")
    st.caption(
        "Classifier, anomaly, and evidence scores stay distinct. "
        "Model contributions are not investigator conclusions."
    )
    meta1, meta2, meta3, meta4 = st.columns(4)
    meta1.metric("Alerts", f"{len(snapshot.alerts):,}")
    meta2.metric("Model", snapshot.model_name or "unavailable")
    meta3.metric("Stage", snapshot.model_stage or "unavailable")
    meta4.metric(
        "Validation threshold",
        "n/a" if snapshot.threshold is None else f"{snapshot.threshold:.4f}",
    )
    if snapshot.score_notes:
        with st.expander("Score notes", expanded=False):
            for kind, note in snapshot.score_notes.items():
                st.write(f"**{kind}** — {note}")

    filters = st.columns(3)
    if snapshot.alerts.empty:
        statuses: list[str] = []
        channels: list[str] = []
    else:
        statuses = sorted(snapshot.alerts["status"].dropna().unique().tolist())
        channels = sorted(snapshot.alerts["channel"].dropna().unique().tolist())
    status_filter = filters[0].multiselect("Status", statuses, default=statuses)
    channel_filter = filters[1].multiselect("Channel", channels, default=channels)
    min_points = filters[2].slider(
        "Minimum evidence points",
        min_value=0,
        max_value=100,
        value=0,
        step=5,
    )
    frame = snapshot.alerts
    if not frame.empty:
        frame = frame[
            frame["status"].isin(status_filter)
            & frame["channel"].isin(channel_filter)
            & (frame["operational_risk_score"] >= min_points)
        ]
    st.dataframe(_format_alert_table(frame), use_container_width=True, hide_index=True)

    chart_col, table_col = st.columns(2)
    with chart_col:
        st.plotly_chart(
            reason_counts_figure(snapshot.reason_counts),
            use_container_width=True,
        )
    with table_col:
        st.subheader("Reason-code counts")
        st.dataframe(snapshot.reason_counts, use_container_width=True, hide_index=True)

    st.subheader("Open a case from an alert")
    open_ids = (
        frame.loc[frame["status"] == "open", "alert_id"].astype(int).tolist()
        if not frame.empty
        else []
    )
    if not open_ids:
        st.info("No open alerts match the current filters.")
        return
    selected = st.selectbox("Alert id", open_ids)
    if st.button("Open investigation", type="primary"):
        try:
            case_id = open_alert_case(
                settings.database_path,
                int(selected),
                actor,
                datetime.now(),
            )
            st.success(f"Opened case {case_id} from alert {selected}.")
            st.session_state["selected_case_id"] = case_id
        except DashboardError as exc:
            st.error(str(exc))


def _render_investigations(settings, actor: str) -> None:
    st.title("Investigation workspace")
    st.caption(
        "Lifecycle actions call ``sentinel.investigations.workflow``. "
        "Emails and phone numbers are withheld. Disposition needs a rationale."
    )
    cases = list_cases(settings)
    if cases.empty:
        st.info("No cases yet. Open one from the alert queue.")
        return
    labels = {
        int(row.case_id): f"{row.case_number} · {row.status} · account {row.account_id}"
        for row in cases.itertuples()
    }
    default = st.session_state.get("selected_case_id", int(cases.iloc[0]["case_id"]))
    options = list(labels.keys())
    index = options.index(default) if default in options else 0
    case_id = st.selectbox("Case", options, index=index, format_func=lambda value: labels[value])
    st.session_state["selected_case_id"] = case_id
    workspace = load_case_workspace(settings, int(case_id))
    case_row = workspace.case.iloc[0]

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Status", str(case_row["status"]))
    k2.metric("Priority", str(case_row["priority"] or "n/a"))
    k3.metric("Customer id", str(case_row["customer_id"]))
    k4.metric("Account", str(case_row["account_number_masked"]))
    st.write(
        f"Segment **{case_row['segment']}** · region **{case_row['region']}** · "
        f"account status **{case_row['account_status']}** · "
        f"disposition **{case_row['disposition'] or 'none'}**"
    )
    st.caption(
        "Segment and region are investigation context only. "
        "They are not model inputs. Emails and phone numbers are withheld."
    )
    if case_row["disposition_rationale"]:
        st.write(f"Disposition rationale: {case_row['disposition_rationale']}")

    tab_tx, tab_evidence, tab_notes, tab_audit, tab_actions = st.tabs(
        ["Transactions", "Evidence", "Notes", "Audit", "Actions"]
    )
    with tab_tx:
        st.dataframe(
            _format_money_frame(workspace.transactions, ["amount_cents"]),
            use_container_width=True,
            hide_index=True,
        )
    with tab_evidence:
        st.dataframe(workspace.evidence, use_container_width=True, hide_index=True)
        st.dataframe(
            _format_money_frame(workspace.alerts, ["amount_cents"]),
            use_container_width=True,
            hide_index=True,
        )
    with tab_notes:
        if workspace.notes.empty:
            st.caption("No notes on this case.")
        else:
            st.dataframe(workspace.notes, use_container_width=True, hide_index=True)
        body = st.text_area("New note", max_chars=4000, height=120)
        if st.button("Add note"):
            try:
                note_id = add_case_note(
                    settings.database_path,
                    int(case_id),
                    actor,
                    body,
                    datetime.now(),
                )
                st.success(f"Stored note {note_id}.")
            except DashboardError as exc:
                st.error(str(exc))
    with tab_audit:
        st.dataframe(workspace.audit, use_container_width=True, hide_index=True)
    with tab_actions:
        current = str(case_row["status"])
        allowed = sorted(destination for source, destination in TRANSITIONS if source == current)
        new_status = st.selectbox("Next status", allowed or STATUS_OPTIONS)
        disposition = None
        rationale = None
        if new_status == "DISPOSITIONED":
            disposition = st.selectbox("Disposition", sorted(DISPOSITIONS))
            rationale = st.text_area("Disposition rationale", max_chars=4000, height=100)
        if st.button("Apply transition", type="primary"):
            try:
                status = transition_case(
                    settings.database_path,
                    int(case_id),
                    new_status,
                    actor,
                    datetime.now(),
                    disposition=disposition,
                    rationale=rationale,
                )
                st.success(f"Case moved to {status}.")
            except DashboardError as exc:
                st.error(str(exc))
        open_ids = workspace.open_alerts_on_account["alert_id"].astype(int).tolist()
        if open_ids:
            link_id = st.selectbox("Link open alert on this account", open_ids)
            if st.button("Link alert"):
                try:
                    link_case_alert(
                        settings.database_path,
                        int(case_id),
                        int(link_id),
                        actor,
                        datetime.now(),
                    )
                    st.success(f"Linked alert {link_id}.")
                except DashboardError as exc:
                    st.error(str(exc))


def _render_analytics(settings) -> None:
    snapshot = load_fraud_analytics(settings)
    st.title("Fraud analytics")
    binary = (
        snapshot.label_counts["legitimate"] + snapshot.label_counts["confirmed_fraud"]
    )
    st.caption(
        f"Book labels · legitimate {snapshot.label_counts['legitimate']:,} · "
        f"confirmed {snapshot.label_counts['confirmed_fraud']:,} · "
        f"suspected {snapshot.label_counts['suspected_activity']:,} · "
        f"confirmed share of binary {_pct(snapshot.label_counts['confirmed_fraud'], binary)}%"
    )
    left, right = st.columns(2)
    with left:
        st.plotly_chart(channel_share_figure(snapshot.channels), use_container_width=True)
        st.dataframe(snapshot.channels, use_container_width=True, hide_index=True)
    with right:
        st.plotly_chart(typology_figure(snapshot.typologies), use_container_width=True)
        st.dataframe(snapshot.typologies, use_container_width=True, hide_index=True)
    st.plotly_chart(activity_heatmap_figure(snapshot.hour_weekday), use_container_width=True)
    st.dataframe(snapshot.hour_weekday, use_container_width=True, hide_index=True)


def _render_model(settings) -> None:
    snapshot = load_model_performance(settings)
    st.title("Model performance")
    st.caption(
        "Figures are copied from ``reports/model/metrics.json``. "
        "Classifier scores are uncalibrated. Thresholds were chosen on validation."
    )
    m1, m2, m3 = st.columns(3)
    m1.metric("Queue model", snapshot.selected_model or "unavailable")
    m2.metric("Queue stage", snapshot.selected_stage or "unavailable")
    m3.metric(
        "Validation threshold",
        "n/a" if snapshot.threshold is None else f"{snapshot.threshold:.4f}",
    )
    left, right = st.columns(2)
    with left:
        st.plotly_chart(
            model_metric_figure(snapshot.comparison, "test_f1", "Stratified test F1"),
            use_container_width=True,
        )
    with right:
        st.plotly_chart(
            model_metric_figure(
                snapshot.comparison,
                "test_alert_volume",
                "Alert volume at the validation threshold",
            ),
            use_container_width=True,
        )
    st.subheader("Measured comparison table")
    st.dataframe(snapshot.comparison, use_container_width=True, hide_index=True)
    if snapshot.queue_summary:
        with st.expander("Queue summary", expanded=False):
            st.json(snapshot.queue_summary)


def _format_alert_table(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return frame
    out = frame.copy()
    if "amount_cents" in out.columns:
        out["amount_usd"] = out["amount_cents"].map(_money)
        out = out.drop(columns=["amount_cents"])
    preferred = [
        column
        for column in (
            "alert_id",
            "priority",
            "status",
            "account_id",
            "channel",
            "transaction_type",
            "amount_usd",
            "operational_risk_score",
            "classifier_score",
            "anomaly_score",
            "case_id",
            "transaction_id",
            "timestamp",
        )
        if column in out.columns
    ]
    return out[preferred]


def _format_money_frame(frame: pd.DataFrame, cent_columns: list[str]) -> pd.DataFrame:
    if frame.empty:
        return frame
    out = frame.copy()
    for column in cent_columns:
        if column in out.columns:
            out[column.replace("_cents", "_usd")] = out[column].map(_money)
            out = out.drop(columns=[column])
    return out


def _money(cents: object) -> str:
    value = int(cents) / 100
    return f"${value:,.2f}"


def _pct(numerator: int, denominator: int) -> str:
    if denominator <= 0:
        return "0.00"
    return f"{(100.0 * numerator / denominator):.2f}"


def _inject_style() -> None:
    st.markdown(
        """
        <style>
        .stApp {
            background: #0a0e14;
            color: #e8eef6;
        }
        [data-testid="stSidebar"] {
            background: #0d1219;
            border-right: 1px solid #273041;
        }
        .banner {
            color: #93a0b4;
            font-size: 0.85rem;
            margin-bottom: 0.75rem;
        }
        div[data-testid="stMetricValue"] {
            color: #e8eef6;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
