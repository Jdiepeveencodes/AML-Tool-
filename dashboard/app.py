"""Sentinel financial-crimes operations console.

Educational Streamlit presentation for the fictional Sentinel Community Bank.
Business rules live in ``src/sentinel``. This module only renders measured
figures and collects investigator input.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

import pandas as pd
import streamlit as st

from sentinel.config import Settings, load_settings
from sentinel.dashboard.actions import (
    add_case_note,
    link_case_alert,
    open_alert_case,
    transition_case,
)
from sentinel.dashboard.charts import (
    activity_heatmap_figure,
    channel_share_figure,
    daily_confirmed_figure,
    daily_volume_figure,
    model_metric_figure,
    reason_counts_figure,
    typology_figure,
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
from sentinel.dashboard.tables import (
    OPEN_ALERT_PARAM,
    format_audit_frame,
    humanize_token,
    mark_queue_model,
    parse_open_alert_id,
    prepare_history_frame,
    prepare_money_frame,
    render_alert_table,
    render_table,
)
from sentinel.dashboard.theme import PAGE_TITLES, asset_path
from sentinel.data.constants import (
    REASON_MODEL,
    REASON_OBSERVABLE,
    SCORE_ANOMALY,
    SCORE_CLASSIFIER,
    SCORE_OPERATIONAL,
)
from sentinel.demo import (
    demo_mode_enabled,
    isolate_session_database,
    require_public_snapshot,
    reset_session_database,
    session_directory,
)
from sentinel.exceptions import DashboardError
from sentinel.investigations.workflow import DISPOSITIONS, TRANSITIONS

PAGES = PAGE_TITLES

STATUS_OPTIONS = sorted({destination for _source, destination in TRANSITIONS})
CARD_HEIGHT = 420
PRIORITY_ORDER = ("high", "medium", "low")
QUEUE_FILTER_KEYS = (
    "queue_status",
    "queue_channel",
    "queue_min_points",
    "queue_priority",
    "queue_type",
    "queue_dates",
)


def main() -> None:
    """Launch the operations console."""
    icon = asset_path("sentinel.ico")
    st.set_page_config(
        page_title="Sentinel operations console",
        page_icon=str(icon) if icon.is_file() else "S",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    _inject_style()
    _render_brand()
    try:
        settings, actor = _render_shell_controls()
    except DashboardError as exc:
        st.error(str(exc), title="Console could not load this page")
        return
    st.caption(
        "Educational simulation · measured figures only · "
        "no SAR filing or account restriction"
    )
    _consume_open_alert_link()
    if st.session_state.pop("_alert_link_error", False):
        st.error(
            "The alert link is not a valid identifier.",
            title="Invalid alert link",
        )
    pages, investigation = _navigation_pages()
    page = st.navigation(pages, position="sidebar")
    if st.session_state.pop("_go_investigations", False):
        st.switch_page(investigation)
    st.session_state["console_page"] = page.title
    pending_case = st.session_state.pop("_pending_alert_id", None)
    if pending_case is not None:
        _bind_case_from_alert(settings, actor, int(pending_case))
    flash = st.session_state.pop("flash", None)
    if flash:
        st.success(flash)
    flash_error = st.session_state.pop("flash_error", None)
    if flash_error:
        st.error(flash_error, title="Action did not complete")
    try:
        page.run()
    except DashboardError as exc:
        st.error(str(exc), title="Console could not load this page")


def _navigation_pages() -> tuple[dict[str, list[object]], object]:
    """Return the five live console pages and the investigation page object."""
    open_investigation = "_pending_alert_id" in st.session_state
    investigation = st.Page(
        _page_investigations,
        title="Investigation workspace",
        icon=":material/policy:",
        default=open_investigation,
        url_path="investigations",
        help=(
            "Review a case: linked alert, evidence, history, "
            "notes, lifecycle actions, and audit history."
        ),
    )
    pages = {
        "Workspace": [
            st.Page(
                _page_overview,
                title="Executive overview",
                icon=":material/dashboard:",
                default=not open_investigation,
                url_path="overview",
                help=(
                    "Operational workload: monitored volume, open alerts, "
                    "open investigations, and the priority queue."
                ),
            ),
            st.Page(
                _page_queue,
                title="Alert queue",
                icon=":material/notifications:",
                url_path="alert-queue",
                help=(
                    "Filter scored alerts, inspect reason codes, and open "
                    "a case for investigation."
                ),
            ),
            investigation,
        ],
        "Intelligence": [
            st.Page(
                _page_analytics,
                title="Fraud analytics",
                icon=":material/analytics:",
                url_path="fraud-analytics",
                help=(
                    "Simulated ground-truth analytics by channel, typology, "
                    "and hour. Not investigator evidence."
                ),
            ),
            st.Page(
                _page_model,
                title="Model performance",
                icon=":material/monitoring:",
                url_path="model-performance",
                help=(
                    "Measured comparison from metrics.json. Scores are "
                    "uncalibrated and thresholds were chosen on validation."
                ),
            ),
        ],
    }
    return pages, investigation


def _page_overview() -> None:
    settings, actor = _current_context()
    _render_overview(settings, actor)


def _page_queue() -> None:
    settings, actor = _current_context()
    _render_queue(settings, actor)


def _page_investigations() -> None:
    settings, actor = _current_context()
    _render_investigations(settings, actor)


def _page_analytics() -> None:
    settings, _actor = _current_context()
    _render_analytics(settings)


def _page_model() -> None:
    settings, _actor = _current_context()
    _render_model(settings)


def _current_context() -> tuple[Settings, str]:
    actor = str(st.session_state.get("investigator_id", "investigator-demo"))
    return _load_console_settings(), actor


def _load_console_settings() -> Settings:
    """Load the shared book, or a private copy when demonstration mode is on."""
    demo = demo_mode_enabled()
    profile = "baseline" if demo else str(st.session_state.get("profile", "baseline"))
    settings = load_settings(profile=profile)
    if not demo:
        return settings
    require_public_snapshot(settings)
    if "demo_session_id" not in st.session_state:
        st.session_state["demo_session_id"] = uuid.uuid4().hex
    directory = session_directory(str(st.session_state["demo_session_id"]))
    if st.session_state.pop("_demo_reset", False):
        return reset_session_database(settings, directory)
    return isolate_session_database(settings, directory)


def _render_brand() -> None:
    mark = asset_path("sentinel_icon.png")
    if mark.is_file():
        st.logo(str(mark), size="large")


def _render_shell_controls():
    """Sidebar context that persists across the five pages."""
    if "investigator_id" not in st.session_state:
        st.session_state["investigator_id"] = "investigator-demo"
    if "profile" not in st.session_state:
        st.session_state["profile"] = "baseline"
    demo = demo_mode_enabled()
    with st.sidebar:
        st.caption("Financial crime intelligence")
        if demo:
            st.session_state["profile"] = "baseline"
            profile = "baseline"
            if st.button("Reset demonstration"):
                st.session_state["_demo_reset"] = True
                st.rerun()
        else:
            profile = st.selectbox("Profile", options=["baseline", "test"], key="profile")
        settings = _load_console_settings()
        actor = st.text_input("Investigator id", key="investigator_id", max_chars=80)
        st.badge("Educational simulation", color="blue")
        if demo:
            st.badge("Private session", color="green")
        st.caption(f"{profile} · {settings.database_path.name}")
        st.caption("Synthetic book. Not production banking software.")
    if demo:
        st.info(
            "This browser has a private copy of the synthetic book. "
            "Other visitors cannot see cases you open. "
            "Reset demonstration restores that copy. "
            "The simulation does not file a SAR or restrict an account.",
            title="Demonstration mode",
        )
    return settings, actor


def _consume_open_alert_link() -> None:
    pending_alert = st.query_params.get(OPEN_ALERT_PARAM)
    if pending_alert in (None, ""):
        return
    del st.query_params[OPEN_ALERT_PARAM]
    alert_id = parse_open_alert_id(pending_alert)
    if alert_id is None:
        st.session_state["_alert_link_error"] = True
        return
    st.session_state["_pending_alert_id"] = alert_id
    st.session_state["_go_investigations"] = True


def _render_overview(settings, actor: str) -> None:
    snapshot = load_overview(settings)
    st.title("Fraud operations overview")
    st.caption(
        "Operational workload for the synthetic book. "
        "Ground-truth labels are not shown on this page."
    )
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Transactions monitored", f"{snapshot.transaction_count:,}")
    c2.metric("Open alerts", f"{snapshot.open_alerts:,}")
    c3.metric("Open investigations", f"{snapshot.open_investigations:,}")
    c4.metric("Alerted value", _money(snapshot.alerted_value_cents))
    m1, m2, m3 = st.columns(3)
    m1.metric("Queue model", humanize_token(snapshot.model_name) or "not in queue report")
    m2.metric("Queue stage", humanize_token(snapshot.model_stage) or "not in queue report")
    m3.metric(
        "Validation threshold",
        "n/a" if snapshot.threshold is None else f"{snapshot.threshold:.4f}",
    )

    chart_col, queue_col = st.columns((1.5, 1), gap="medium")
    with chart_col:
        with st.container(border=True, height=CARD_HEIGHT):
            st.markdown("**Daily activity**")
            st.plotly_chart(
                daily_volume_figure(snapshot.daily_activity),
                width="stretch",
                height="stretch",
                alt="Daily transaction volume. Ground-truth labels are not included.",
            )
            st.caption(
                "Monitored transaction counts only. "
                "Simulated confirmed fraud is on Fraud analytics."
            )
    with queue_col:
        with st.container(border=True, height=CARD_HEIGHT):
            st.markdown("**Priority alerts**")
            st.caption("Sorted by evidence points, then classifier score. Scores are uncalibrated.")
            if snapshot.priority_alerts.empty:
                st.info(
                    "Run the Phase 4 queue after training to populate priority alerts.",
                    title="No open alerts",
                )
            else:
                render_alert_table(
                    snapshot.priority_alerts,
                    alt="Highest-priority open alerts. Alert ID opens an investigation.",
                    height="stretch",
                )

    with st.expander("Daily transaction counts"):
        daily = snapshot.daily_activity.copy()
        if "day" in daily.columns:
            daily["day"] = pd.to_datetime(daily["day"], errors="coerce")
        render_table(
            daily,
            alt="Daily transaction counts",
            height=280,
        )


def _render_queue(settings, actor: str) -> None:
    snapshot = load_alert_queue(settings)
    st.title("Alert queue")
    st.caption(
        "Classifier, anomaly, and evidence scores stay distinct. "
        "Model contributions are not investigator conclusions. "
        "Click an Alert ID to open the investigation."
    )
    meta1, meta2, meta3, meta4 = st.columns(4)
    meta1.metric("Alerts", f"{len(snapshot.alerts):,}")
    meta2.metric("Model", humanize_token(snapshot.model_name) or "not in queue report")
    meta3.metric("Stage", humanize_token(snapshot.model_stage) or "not in queue report")
    meta4.metric(
        "Validation threshold",
        "n/a" if snapshot.threshold is None else f"{snapshot.threshold:.4f}",
    )
    if snapshot.score_notes:
        with st.expander("Score notes", expanded=False):
            for kind, note in snapshot.score_notes.items():
                st.write(f"**{humanize_token(kind)}** — {note}")

    if snapshot.alerts.empty:
        st.info(
            "Run the Phase 4 queue after training to populate this list.",
            title="No alerts",
        )
        return

    frame = _filtered_queue(snapshot.alerts)
    st.caption(f"Showing {len(frame):,} of {len(snapshot.alerts):,} alerts.")
    render_alert_table(
        frame,
        alt="Filtered alert queue. Alert ID opens an investigation.",
        height=420,
    )

    chart_col, table_col = st.columns(2, gap="medium")
    with chart_col:
        with st.container(border=True, height=CARD_HEIGHT):
            st.plotly_chart(
                reason_counts_figure(snapshot.reason_counts),
                width="stretch",
                height="stretch",
                alt="Alert reason counts split by observable evidence and model contribution",
            )
    with table_col:
        with st.container(border=True, height=CARD_HEIGHT):
            st.markdown("**Reason-code counts**")
            render_table(
                snapshot.reason_counts,
                alt="Reason-code counts by observable evidence and model contribution",
                height="stretch",
            )

    st.subheader("Open a case from an alert")
    open_ids = (
        frame.loc[frame["status"] == "open", "alert_id"].astype(int).tolist()
        if not frame.empty
        else []
    )
    if not open_ids:
        st.info(
            "Clear filters or widen the date range to see more rows.",
            title="No matching alerts",
        )
        return
    st.session_state["_queue_open_ids"] = open_ids
    st.session_state["queue_open_id"] = coerce_id_choice(
        open_ids, st.session_state.get("queue_open_id")
    )
    selected = st.selectbox(
        "Alert id",
        open_ids,
        key="queue_open_id",
        persist_state="session",
    )
    _render_alert_preview(frame, snapshot.alert_reasons, int(selected))
    st.button(
        "Open investigation",
        type="primary",
        on_click=_queue_investigation,
    )


def _render_investigations(settings, actor: str) -> None:
    st.title("Investigation workspace")
    st.caption(
        "Lifecycle actions call the investigation workflow. "
        "This educational simulation does not file a SAR or restrict an account. "
        "Emails and phone numbers are withheld. Disposition needs a rationale."
    )
    cases = list_cases(settings)
    if cases.empty:
        st.info(
            "Open an investigation from a high-priority alert on the Alert queue page.",
            title="No cases yet",
        )
        return
    labels = {
        int(row.case_id): f"{row.case_number} · {row.status} · account {row.account_id}"
        for row in cases.itertuples()
    }
    options = list(labels.keys())
    st.session_state["selected_case_id"] = coerce_id_choice(
        options, st.session_state.get("selected_case_id")
    )
    case_id = st.selectbox(
        "Case",
        options,
        format_func=lambda value: labels[value],
        key="selected_case_id",
        persist_state="session",
    )
    workspace = load_case_workspace(settings, int(case_id))
    case_row = workspace.case.iloc[0]
    trigger = _trigger_alert(workspace.alerts)
    trigger_id = None if trigger is None else int(trigger["alert_id"])

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Status", str(case_row["status"]))
    k2.metric("Priority", str(case_row["priority"] or "n/a"))
    k3.metric("Customer id", str(case_row["customer_id"]))
    k4.metric("Account", str(case_row["account_number_masked"]))
    a1, a2, a3, a4 = st.columns(4)
    a1.metric("Linked alert", "n/a" if trigger_id is None else str(trigger_id))
    a2.metric(
        "Amount",
        "n/a" if trigger is None else _money(trigger["amount_cents"]),
    )
    a3.metric(
        "Channel",
        "n/a" if trigger is None else (humanize_token(trigger["channel"]) or "n/a"),
    )
    a4.metric(
        "Alert time",
        "n/a" if trigger is None else _stamp(trigger["timestamp"]),
    )
    s1, s2, s3, s4 = st.columns(4)
    ops = score_for_alert(workspace.scores, trigger_id or 0, SCORE_OPERATIONAL)
    clf = score_for_alert(workspace.scores, trigger_id or 0, SCORE_CLASSIFIER)
    anom = score_for_alert(workspace.scores, trigger_id or 0, SCORE_ANOMALY)
    s1.metric("Evidence points", _format_score(ops, integer=True))
    s2.metric("Classifier score", _format_score(clf))
    s3.metric("Anomaly score", _format_score(anom))
    s4.metric("Linked alerts", f"{len(workspace.alerts):,}")
    st.write(
        f"Segment **{case_row['segment']}** · region **{case_row['region']}** · "
        f"account status **{case_row['account_status']}** · "
        f"disposition **{humanize_token(case_row['disposition']) or 'none'}**"
    )
    if trigger_id is not None:
        observable = _reason_labels(workspace.reasons, trigger_id, REASON_OBSERVABLE)
        modeled = _reason_labels(workspace.reasons, trigger_id, REASON_MODEL)
        st.write(f"**Observable evidence:** {observable}")
        st.write(f"**Model contribution:** {modeled}")
    st.caption(
        "Segment and region are investigation context only. They are not model inputs. "
        "Classifier and anomaly scores are uncalibrated. Evidence points are not a "
        "confirmed-fraud probability. Model contributions are SHAP reason codes, not "
        "conclusions. Ground truth is not shown on this page. Emails and phone numbers "
        "are withheld."
    )
    if case_row["disposition_rationale"]:
        st.write(f"Disposition rationale: {case_row['disposition_rationale']}")

    tab_evidence, tab_history, tab_notes, tab_audit = st.tabs(
        [
            "Evidence",
            "History",
            "Notes & disposition",
            "Audit",
        ]
    )
    with tab_evidence:
        st.caption(
            "Observable evidence is investigator-facing. Model contributions are not "
            "conclusions. Ground-truth labels are not loaded here."
        )
        observable = workspace.reasons[workspace.reasons["source"] == REASON_OBSERVABLE]
        modeled = workspace.reasons[workspace.reasons["source"] == REASON_MODEL]
        left, right = st.columns(2, gap="medium")
        with left:
            st.markdown("**Observable evidence**")
            render_table(
                prepare_money_frame(observable, []),
                alt="Observable evidence reason codes for linked alerts",
                height=220,
            )
        with right:
            st.markdown("**Model contribution**")
            render_table(
                prepare_money_frame(modeled, []),
                alt="Model contribution reason codes for linked alerts",
                height=220,
            )
        render_table(
            prepare_money_frame(workspace.evidence, []),
            alt="Evidence attached to this case",
            height=240,
        )
        render_table(
            prepare_money_frame(workspace.alerts, ["amount_cents"]),
            alt="Alerts linked to this case",
            height=220,
        )
    with tab_history:
        st.caption(
            "Debits are shown as negative amounts. Direction is labeled separately. "
            "History is limited to activity known at or before the alert timestamp."
        )
        render_table(
            prepare_history_frame(workspace.transactions),
            alt="Account transactions known at or before the alert timestamp",
        )
    with tab_notes:
        if workspace.notes.empty:
            st.info("Add a note below. This simulation does not file a SAR.", title="No notes")
        else:
            render_table(
                prepare_money_frame(workspace.notes, []),
                alt="Investigator notes on this case",
                height=240,
            )
        draft_key = f"note_draft_{int(case_id)}"
        st.text_area(
            "New note",
            max_chars=4000,
            height=120,
            key=draft_key,
            persist_state="session",
        )
        st.button(
            "Add note",
            on_click=_submit_note,
            args=(settings.database_path, int(case_id), actor, draft_key),
        )
        current = str(case_row["status"])
        allowed = sorted(
            destination for source, destination in TRANSITIONS if source == current
        )
        new_status = st.selectbox(
            "Next status",
            allowed or STATUS_OPTIONS,
            key=f"next_status_{int(case_id)}",
            disabled=not allowed,
        )
        disposition = None
        rationale = None
        if new_status == "DISPOSITIONED":
            disposition = st.selectbox(
                "Disposition",
                sorted(DISPOSITIONS),
                key=f"disposition_{int(case_id)}",
                format_func=humanize_token,
            )
            rationale = st.text_area(
                "Disposition rationale",
                max_chars=4000,
                height=100,
                key=f"rationale_{int(case_id)}",
            )
        if st.button("Apply transition", type="primary", disabled=not allowed):
            _confirm_transition_dialog(
                settings.database_path,
                int(case_id),
                str(new_status),
                actor,
                disposition,
                rationale,
            )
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
                    st.error(str(exc), title="Could not link alert")
    with tab_audit:
        st.caption("Audit summaries omit note text and disposition rationale wording.")
        render_table(
            format_audit_frame(workspace.audit),
            alt="Audit history for this case",
        )


def _render_analytics(settings) -> None:
    snapshot = load_fraud_analytics(settings)
    st.title("Fraud analytics")
    binary = (
        snapshot.label_counts["legitimate"] + snapshot.label_counts["confirmed_fraud"]
    )
    st.caption(
        "Simulated ground truth from fraud_labels. Not investigator evidence. "
        f"Legitimate {snapshot.label_counts['legitimate']:,} · "
        f"confirmed {snapshot.label_counts['confirmed_fraud']:,} · "
        f"suspected {snapshot.label_counts['suspected_activity']:,} · "
        f"confirmed share of binary {_pct(snapshot.label_counts['confirmed_fraud'], binary)}%."
    )
    with st.container(border=True, height=CARD_HEIGHT):
        st.plotly_chart(
            daily_confirmed_figure(snapshot.daily_activity),
            width="stretch",
            height=280,
            alt=(
                "Daily transaction volume with simulated confirmed-fraud counts "
                "on a second axis"
            ),
        )
        st.caption(
            "Transaction counts on the left axis. Simulated confirmed-fraud counts on the right."
        )
    left, right = st.columns(2, gap="medium")
    with left:
        with st.container(border=True, height=CARD_HEIGHT):
            st.plotly_chart(
                channel_share_figure(snapshot.channels),
                width="stretch",
                height=280,
                alt="Simulated confirmed-fraud share by channel with confirmed counts",
            )
            render_table(
                snapshot.channels,
                alt="Channel transaction counts and confirmed-fraud share",
                height=160,
            )
    with right:
        with st.container(border=True, height=CARD_HEIGHT):
            st.plotly_chart(
                typology_figure(snapshot.typologies),
                width="stretch",
                height=280,
                alt="Simulated confirmed-fraud counts by typology",
            )
            render_table(
                snapshot.typologies,
                alt="Confirmed-fraud typology counts and shares",
                height=160,
            )
    with st.container(border=True):
        st.plotly_chart(
            activity_heatmap_figure(snapshot.hour_weekday),
            width="stretch",
            alt="Book transaction counts by hour of day and weekday",
        )
        st.caption("Hour and weekday counts are book activity, not fraud labels.")
        render_table(
            snapshot.hour_weekday,
            alt="Hour and weekday transaction counts",
            height=280,
        )


def _render_model(settings) -> None:
    snapshot = load_model_performance(settings)
    st.title("Model performance")
    st.caption(
        "Figures are copied from the measured metrics file. "
        "Classifier scores are uncalibrated. Thresholds were chosen on validation. "
        "No metrics are added beyond that file."
    )
    m1, m2, m3 = st.columns(3)
    m1.metric("Queue model", humanize_token(snapshot.selected_model) or "not in queue report")
    m2.metric("Queue stage", humanize_token(snapshot.selected_stage) or "not in queue report")
    m3.metric(
        "Validation threshold",
        "n/a" if snapshot.threshold is None else f"{snapshot.threshold:.4f}",
    )
    comparison = mark_queue_model(
        snapshot.comparison, snapshot.selected_model, snapshot.selected_stage
    )
    left, right = st.columns(2, gap="medium")
    with left:
        with st.container(border=True, height=CARD_HEIGHT):
            st.plotly_chart(
                model_metric_figure(
                    snapshot.comparison,
                    "test_f1",
                    "Stratified test F1",
                    selected_model=snapshot.selected_model,
                ),
                width="stretch",
                height="stretch",
                alt=(
                    "Stratified test F1 before and after augmentation. "
                    "The queue model is highlighted."
                ),
            )
    with right:
        with st.container(border=True, height=CARD_HEIGHT):
            st.plotly_chart(
                model_metric_figure(
                    snapshot.comparison,
                    "test_alert_volume",
                    "Alert volume at the validation threshold",
                    selected_model=snapshot.selected_model,
                ),
                width="stretch",
                height="stretch",
                alt=(
                    "Alert volume at the validation threshold before and after "
                    "augmentation. The queue model is highlighted."
                ),
            )
    st.subheader("Measured comparison table")
    st.caption("The queue-selected model and stage are marked Selected.")
    render_table(
        comparison,
        alt="Measured model comparison copied from metrics.json",
        height=320,
    )
    if snapshot.queue_summary:
        with st.expander("Queue summary", expanded=False):
            st.json(snapshot.queue_summary)


def _filtered_queue(alerts: pd.DataFrame) -> pd.DataFrame:
    """Render queue filters and return the constrained alert frame."""
    statuses = sorted(alerts["status"].dropna().astype(str).unique().tolist())
    channels = sorted(alerts["channel"].dropna().astype(str).unique().tolist())
    types = sorted(alerts["transaction_type"].dropna().astype(str).unique().tolist())
    present = set(alerts["priority"].dropna().astype(str).tolist())
    priorities = [band for band in PRIORITY_ORDER if band in present]
    stamps = pd.to_datetime(alerts["timestamp"], errors="coerce").dropna()
    min_day = stamps.min().date() if not stamps.empty else None
    max_day = stamps.max().date() if not stamps.empty else None

    row1 = st.columns(4, vertical_alignment="bottom")
    status_filter = _as_str_list(
        row1[0].multiselect(
            "Status",
            statuses,
            default=statuses,
            key="queue_status",
            persist_state="session",
        )
    )
    channel_filter = _as_str_list(
        row1[1].multiselect(
            "Channel",
            channels,
            default=channels,
            key="queue_channel",
            persist_state="session",
        )
    )
    if priorities:
        priority_filter = _as_str_list(
            row1[2].pills(
                "Priority",
                priorities,
                default=priorities,
                selection_mode="multi",
                key="queue_priority",
                persist_state="session",
            )
        )
    else:
        row1[2].caption("No priority values.")
        priority_filter = None
    type_filter = _as_str_list(
        row1[3].multiselect(
            "Transaction type",
            types,
            default=types,
            key="queue_type",
            persist_state="session",
        )
    )
    row2 = st.columns((2, 2, 1), vertical_alignment="bottom")
    min_points = int(
        row2[0].slider(
            "Minimum evidence points",
            min_value=0,
            max_value=100,
            value=0,
            step=5,
            key="queue_min_points",
            persist_state="session",
        )
    )
    if min_day is None or max_day is None:
        start_day: date | None = None
        end_day: date | None = None
        row2[1].caption("No alert timestamps to filter.")
    else:
        chosen = row2[1].date_input(
            "Alert date range",
            value=(min_day, max_day),
            min_value=min_day,
            max_value=max_day,
            key="queue_dates",
            persist_state="session",
        )
        start_day, end_day = _date_span(chosen, min_day, max_day)
    row2[2].button("Clear filters", on_click=_clear_queue_filters)
    return filter_alert_frame(
        alerts,
        statuses=status_filter,
        channels=channel_filter,
        min_points=min_points,
        priorities=priority_filter,
        transaction_types=type_filter,
        start_date=start_day,
        end_date=end_day,
    )


def _render_alert_preview(
    frame: pd.DataFrame,
    reasons: pd.DataFrame,
    alert_id: int,
) -> None:
    rows = frame.loc[frame["alert_id"] == alert_id]
    if rows.empty:
        return
    row = rows.iloc[0]
    with st.container(border=True):
        st.markdown("**Selected alert**")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Amount", _money(row["amount_cents"]))
        c2.metric(
            "Evidence points",
            _format_score(row.get("operational_risk_score"), integer=True),
        )
        c3.metric("Classifier score", _format_score(row.get("classifier_score")))
        c4.metric("Anomaly score", _format_score(row.get("anomaly_score")))
        st.write(
            f"Channel **{row['channel']}** · "
            f"type **{humanize_token(row['transaction_type'])}** · "
            f"{_stamp(row['timestamp'])} · priority **{row['priority']}**"
        )
        st.write(
            f"**Observable evidence:** {_reason_labels(reasons, alert_id, REASON_OBSERVABLE)}"
        )
        st.write(
            f"**Model contribution:** {_reason_labels(reasons, alert_id, REASON_MODEL)}"
        )
        st.caption(
            "Scores are uncalibrated. Evidence points are not a confirmed-fraud probability."
        )


def _clear_queue_filters() -> None:
    for key in QUEUE_FILTER_KEYS:
        st.session_state.pop(key, None)


def _as_str_list(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    return [str(item) for item in value]


def _date_span(
    value: object,
    start: date,
    end: date,
) -> tuple[date, date]:
    if isinstance(value, date):
        return value, value
    if isinstance(value, (list, tuple)) and len(value) >= 2 and value[0] and value[1]:
        return value[0], value[1]
    if isinstance(value, (list, tuple)) and len(value) == 1 and value[0]:
        return value[0], value[0]
    return start, end


def _trigger_alert(alerts: pd.DataFrame):
    if alerts.empty:
        return None
    if "created_at" in alerts.columns:
        ordered = alerts.sort_values(["created_at", "alert_id"])
    else:
        ordered = alerts.sort_values("alert_id")
    return ordered.iloc[0]


def _reason_labels(reasons: pd.DataFrame, alert_id: int, source: str) -> str:
    if reasons.empty:
        return "none"
    codes = reasons.loc[
        (reasons["alert_id"] == int(alert_id)) & (reasons["source"] == source),
        "reason_code",
    ].tolist()
    if not codes:
        return "none"
    return ", ".join(humanize_token(code) for code in codes)


def _format_score(value: object, *, integer: bool = False) -> str:
    if value is None:
        return "n/a"
    try:
        if pd.isna(value):
            return "n/a"
    except (TypeError, ValueError):
        return "n/a"
    number = float(value)
    if integer:
        return str(int(number))
    return f"{number:.4f}"


def _stamp(value: object) -> str:
    stamp = pd.to_datetime(value, errors="coerce")
    if pd.isna(stamp):
        return "n/a"
    return stamp.strftime("%Y-%m-%d %H:%M")


def _submit_note(database_path, case_id: int, actor: str, draft_key: str) -> None:
    body = str(st.session_state.get(draft_key, ""))
    try:
        note_id = add_case_note(database_path, case_id, actor, body, datetime.now())
        st.session_state[draft_key] = ""
        st.session_state["flash"] = f"Stored note {note_id}."
    except DashboardError as exc:
        st.session_state["flash_error"] = str(exc)


@st.dialog("Confirm lifecycle change")
def _confirm_transition_dialog(
    database_path,
    case_id: int,
    new_status: str,
    actor: str,
    disposition: str | None,
    rationale: str | None,
) -> None:
    st.write(
        f"Move this case to **{humanize_token(new_status)}**. "
        "This records a lifecycle change. It does not file a SAR or restrict the account."
    )
    if new_status == "DISPOSITIONED":
        st.write(f"Disposition: **{humanize_token(disposition) or 'none'}**")
    if st.button("Confirm", type="primary"):
        try:
            status = transition_case(
                database_path,
                case_id,
                new_status,
                actor,
                datetime.now(),
                disposition=disposition,
                rationale=rationale,
            )
            st.session_state["flash"] = f"Case moved to {status}."
            st.rerun()
        except DashboardError as exc:
            st.error(str(exc), title="Transition was not applied")


def _queue_investigation() -> None:
    """Open the workspace on the next run. Safe as a widget callback.

    The investigation page is a callable, so the rerun switches with the
    page object after ``st.navigation`` registers it.
    """
    open_ids = [int(item) for item in st.session_state.get("_queue_open_ids", [])]
    if not open_ids:
        st.session_state["flash_error"] = "No open alerts match the current filters."
        return
    alert_id = coerce_id_choice(open_ids, st.session_state.get("queue_open_id"))
    st.session_state["_pending_alert_id"] = alert_id
    st.session_state["_go_investigations"] = True


def _bind_case_from_alert(settings, actor: str, alert_id: int) -> None:
    """Open or resume the case for one alert."""
    try:
        row = lookup_alert(settings, alert_id).iloc[0]
        case_id = row["case_id"]
        if case_id is not None and not pd.isna(case_id):
            st.session_state["selected_case_id"] = int(case_id)
            st.session_state["flash"] = (
                f"Opened existing case {int(case_id)} from alert {alert_id}."
            )
        else:
            opened = open_alert_case(
                settings.database_path,
                int(alert_id),
                actor,
                datetime.now(),
            )
            st.session_state["selected_case_id"] = opened
            st.session_state["flash"] = f"Opened case {opened} from alert {alert_id}."
    except DashboardError as exc:
        st.error(str(exc), title="Could not open investigation")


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
        div[data-testid="stMetricValue"] {
            font-variant-numeric: tabular-nums;
        }
        .sentinel-table-wrap {
            overflow: auto;
            border: 1px solid #334155;
            border-radius: 8px;
        }
        .sentinel-table-wrap--stretch {
            height: 100%;
            max-height: 100%;
        }
        .sentinel-table {
            width: 100%;
            border-collapse: collapse;
            font-variant-numeric: tabular-nums;
            font-size: 0.9rem;
        }
        .sentinel-table th,
        .sentinel-table td {
            padding: 0.45rem 0.65rem;
            border-bottom: 1px solid #334155;
            text-align: left;
            white-space: nowrap;
        }
        .sentinel-table th {
            position: sticky;
            top: 0;
            z-index: 2;
            background: #111827;
            color: #F1F5F9;
            font-weight: 600;
        }
        .sentinel-tip {
            position: relative;
            border-bottom: 1px dotted #94A3B8;
            cursor: help;
        }
        .sentinel-tip:focus {
            outline: 2px solid #38BDF8;
            outline-offset: 2px;
        }
        .sentinel-tip-bubble {
            position: absolute;
            width: 1px;
            height: 1px;
            overflow: hidden;
            clip: rect(0 0 0 0);
        }
        #sentinel-header-bubble {
            position: fixed;
            z-index: 100000;
            width: max-content;
            max-width: 16rem;
            padding: 0.35rem 0.5rem;
            background: #0F172A;
            color: #F8FAFC;
            border: 1px solid #64748B;
            border-radius: 6px;
            font-size: 0.75rem;
            font-weight: 400;
            line-height: 1.35;
            white-space: normal;
            text-align: left;
            box-shadow: 0 8px 20px rgba(15, 23, 42, 0.45);
            pointer-events: none;
        }
        #sentinel-header-bubble[hidden] {
            display: none;
        }
        .sentinel-table td.num,
        .sentinel-table th.num {
            text-align: right;
        }
        .sentinel-table tbody tr:hover td {
            background: #1E293B;
        }
        .sentinel-table a {
            color: #38BDF8;
            text-decoration: underline;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.html(
        """
        <script>
        (() => {
          if (window.__sentinelAlertLinks) {
            return;
          }
          window.__sentinelAlertLinks = true;
          document.addEventListener("click", (event) => {
            const anchor = event.target.closest("a[href^='?open_alert=']");
            if (!anchor) {
              return;
            }
            event.preventDefault();
            window.location.assign(
              new URL(anchor.getAttribute("href"), window.location.href).toString()
            );
          }, true);

          const bubble = document.createElement("div");
          bubble.id = "sentinel-header-bubble";
          bubble.hidden = true;
          document.body.appendChild(bubble);

          const placeBubble = (tip) => {
            const source = tip.querySelector(".sentinel-tip-bubble");
            if (!source) {
              return;
            }
            bubble.textContent = source.textContent;
            bubble.hidden = false;
            const rect = tip.getBoundingClientRect();
            const margin = 8;
            const width = bubble.offsetWidth;
            const height = bubble.offsetHeight;
            let left = rect.left;
            if (left + width > window.innerWidth - margin) {
              left = window.innerWidth - margin - width;
            }
            left = Math.max(margin, left);
            let top = rect.bottom + 6;
            if (top + height > window.innerHeight - margin) {
              top = Math.max(margin, rect.top - height - 6);
            }
            bubble.style.left = `${left}px`;
            bubble.style.top = `${top}px`;
          };
          const hideBubble = () => {
            bubble.hidden = true;
          };
          document.addEventListener("pointerover", (event) => {
            const tip = event.target.closest?.(".sentinel-tip");
            if (tip) {
              placeBubble(tip);
            }
          });
          document.addEventListener("pointerout", (event) => {
            const tip = event.target.closest?.(".sentinel-tip");
            if (!tip) {
              return;
            }
            const next = event.relatedTarget?.closest?.(".sentinel-tip");
            if (next !== tip) {
              hideBubble();
            }
          });
          document.addEventListener("focusin", (event) => {
            const tip = event.target.closest?.(".sentinel-tip");
            if (tip) {
              placeBubble(tip);
            }
          });
          document.addEventListener("focusout", (event) => {
            const tip = event.target.closest?.(".sentinel-tip");
            if (tip) {
              hideBubble();
            }
          });
        })();
        </script>
        """,
        unsafe_allow_javascript=True,
    )


if __name__ == "__main__":
    main()
