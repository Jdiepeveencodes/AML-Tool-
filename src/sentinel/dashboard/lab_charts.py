"""Measured-result charts for the synthetic data laboratory."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from sentinel.dashboard.lab_config import SUSPICION_LABELS, TYPOLOGY_LABELS
from sentinel.dashboard.tables import humanize_token
from sentinel.dashboard.theme import TOKENS, plotly_layout

_ACCENT = TOKENS["accent"]
_GRID = TOKENS["grid"]


def class_mix_figure(counts: dict[str, int]) -> go.Figure:
    """Measured legitimate, confirmed-fraud, and suspicious-only counts."""
    labels = ["Legitimate", "Confirmed simulated fraud", "Suspicious-only activity"]
    keys = ("legitimate", "confirmed_fraud", "suspected_activity")
    figure = go.Figure(
        go.Bar(
            x=labels,
            y=[counts.get(key, 0) for key in keys],
            marker_color=[TOKENS["low"], TOKENS["critical"], TOKENS["high"]],
            name="Measured rows",
        )
    )
    figure.update_layout(
        **plotly_layout("Measured class mix"),
        yaxis={"title": "Rows", "gridcolor": _GRID},
    )
    return figure


def count_bar_figure(counts: dict[str, int], title: str, labels: dict[str, str]) -> go.Figure:
    """Horizontal bars for a measured category map."""
    if not counts:
        return _empty(f"No measured rows for {title.lower()}.")
    ordered = sorted(counts.items(), key=lambda item: item[1])
    figure = go.Figure(
        go.Bar(
            y=[labels.get(key, humanize_token(key)) for key, _value in ordered],
            x=[value for _key, value in ordered],
            orientation="h",
            marker_color=_ACCENT,
            name="Measured rows",
        )
    )
    figure.update_layout(
        **plotly_layout(title),
        xaxis={"title": "Rows", "gridcolor": _GRID},
        yaxis={"title": "", "automargin": True},
        showlegend=False,
    )
    return figure


def typology_count_figure(counts: dict[str, int]) -> go.Figure:
    return count_bar_figure(counts, "Measured confirmed-fraud typology", TYPOLOGY_LABELS)


def suspicion_count_figure(counts: dict[str, int]) -> go.Figure:
    return count_bar_figure(counts, "Measured suspicious-only activity", SUSPICION_LABELS)


def channel_count_figure(channels: pd.DataFrame) -> go.Figure:
    if channels.empty:
        return _empty("No measured channel rows.")
    figure = go.Figure(
        go.Bar(
            x=[humanize_token(value) for value in channels["channel"]],
            y=channels["transactions"],
            marker_color=_ACCENT,
            name="Measured transactions",
        )
    )
    figure.update_layout(
        **plotly_layout("Measured transaction channels"),
        yaxis={"title": "Transactions", "gridcolor": _GRID},
        showlegend=False,
    )
    return figure


def amount_figure(rows: pd.DataFrame) -> go.Figure:
    if rows.empty:
        return _empty("No measured amounts.")
    figure = go.Figure()
    for role, label, color in (
        ("legitimate", "Legitimate", TOKENS["low"]),
        ("confirmed_fraud", "Confirmed simulated fraud", TOKENS["critical"]),
        ("suspected_activity", "Suspicious-only", TOKENS["high"]),
    ):
        subset = rows[rows["label_role"] == role]
        if subset.empty:
            continue
        figure.add_trace(
            go.Histogram(
                x=subset["amount_cents"].astype(float) / 100.0,
                name=label,
                marker_color=color,
                opacity=0.75,
            )
        )
    figure.update_layout(
        **plotly_layout("Measured transaction amounts"),
        barmode="overlay",
        xaxis={"title": "Amount (USD)", "gridcolor": _GRID},
        yaxis={"title": "Transactions", "gridcolor": _GRID},
    )
    return figure


def customer_activity_figure(activity: pd.DataFrame) -> go.Figure:
    if activity.empty:
        return _empty("No measured customer activity.")
    figure = go.Figure(
        go.Histogram(
            x=activity["transactions"],
            marker_color=_ACCENT,
            name="Customers",
        )
    )
    figure.update_layout(
        **plotly_layout("Measured customer activity"),
        xaxis={"title": "Transactions per customer", "gridcolor": _GRID},
        yaxis={"title": "Customers", "gridcolor": _GRID},
        showlegend=False,
    )
    return figure


def missingness_figure(missing: pd.DataFrame) -> go.Figure:
    if missing.empty:
        return _empty("No measured missingness.")
    figure = go.Figure(
        go.Bar(
            x=[humanize_token(value) for value in missing["field"]],
            y=missing["missing_rows"],
            marker_color=TOKENS["text_muted"],
            name="Missing rows",
        )
    )
    figure.update_layout(
        **plotly_layout("Measured missing optional fields"),
        yaxis={"title": "Missing rows", "gridcolor": _GRID},
        showlegend=False,
    )
    return figure


def overlap_figure(overlap: pd.DataFrame) -> go.Figure:
    if overlap.empty:
        return _empty("No measured overlap indicators.")
    figure = go.Figure(
        go.Bar(
            x=[humanize_token(value) for value in overlap["indicator"]],
            y=overlap["legitimate_rows"],
            marker_color=TOKENS["low"],
            name="Legitimate rows",
        )
    )
    figure.update_layout(
        **plotly_layout("Measured legitimate overlap indicators"),
        yaxis={"title": "Legitimate rows", "gridcolor": _GRID},
        showlegend=False,
    )
    return figure


def comparison_figure(comparison: pd.DataFrame, left_name: str, right_name: str) -> go.Figure:
    if comparison.empty:
        return _empty("Select two validated datasets to compare.")
    figure = go.Figure()
    figure.add_trace(
        go.Bar(
            x=comparison["role"],
            y=comparison[left_name],
            name=left_name,
            marker_color=_ACCENT,
        )
    )
    figure.add_trace(
        go.Bar(
            x=comparison["role"],
            y=comparison[right_name],
            name=right_name,
            marker_color=TOKENS["text_muted"],
        )
    )
    figure.update_layout(
        **plotly_layout("Measured class comparison"),
        barmode="group",
        yaxis={"title": "Rows", "gridcolor": _GRID},
    )
    return figure


def _empty(message: str) -> go.Figure:
    figure = go.Figure()
    figure.add_annotation(text=message, showarrow=False, font={"color": TOKENS["text"]})
    figure.update_layout(**plotly_layout(""), xaxis={"visible": False}, yaxis={"visible": False})
    return figure
