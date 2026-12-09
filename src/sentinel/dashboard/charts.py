"""Plotly figures for the operations console. Each chart has a companion table."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from sentinel.dashboard.tables import COLUMN_LABELS, humanize_token
from sentinel.dashboard.theme import TOKENS, WEEKDAYS, plotly_layout

LINE = TOKENS["accent"]
ACCENT = TOKENS["accent_muted"]
HOT = TOKENS["critical"]
GRID = TOKENS["grid"]
FONT = TOKENS["text"]


def daily_volume_figure(daily: pd.DataFrame) -> go.Figure:
    """Daily transaction volume without ground-truth labels."""
    if daily.empty:
        return _empty("No daily activity rows.")
    figure = go.Figure()
    figure.add_trace(
        go.Scatter(
            x=daily["day"],
            y=daily["transactions"],
            name="Transactions",
            mode="lines",
            line={"color": LINE, "width": 2},
            fill="tozeroy",
            fillcolor="rgba(56,189,248,0.16)",
        )
    )
    figure.update_layout(
        **_layout("Daily monitored volume"),
        yaxis={"title": "Transactions", "gridcolor": GRID, "zeroline": False},
        showlegend=False,
    )
    return figure


def daily_confirmed_figure(daily: pd.DataFrame) -> go.Figure:
    """Daily volume with simulated confirmed-fraud counts."""
    if daily.empty:
        return _empty("No daily activity rows.")
    figure = go.Figure()
    figure.add_trace(
        go.Scatter(
            x=daily["day"],
            y=daily["transactions"],
            name="Transactions",
            mode="lines",
            line={"color": LINE, "width": 2},
            fill="tozeroy",
            fillcolor="rgba(56,189,248,0.16)",
        )
    )
    figure.add_trace(
        go.Scatter(
            x=daily["day"],
            y=daily["confirmed_fraud"],
            name="Simulated confirmed fraud",
            mode="lines",
            line={"color": HOT, "width": 2},
            yaxis="y2",
        )
    )
    figure.update_layout(
        **_layout("Simulated confirmed fraud by day"),
        yaxis={"title": "Transactions", "gridcolor": GRID, "zeroline": False},
        yaxis2={
            "title": "Confirmed fraud",
            "overlaying": "y",
            "side": "right",
            "showgrid": False,
            "zeroline": False,
        },
        legend={"orientation": "h", "y": 1.12},
    )
    return figure


def daily_activity_figure(daily: pd.DataFrame) -> go.Figure:
    """Volume chart, or dual-axis when a confirmed-fraud column is present."""
    if "confirmed_fraud" in daily.columns:
        return daily_confirmed_figure(daily)
    return daily_volume_figure(daily)


def reason_counts_figure(reasons: pd.DataFrame) -> go.Figure:
    """Grouped horizontal bars for observable vs model contributions."""
    if reasons.empty:
        return _empty("No alert reasons.")
    pivot = reasons.pivot_table(
        index="reason_code",
        columns="source",
        values="alert_count",
        aggfunc="sum",
        fill_value=0,
    ).reset_index()
    sort_column = (
        "model_contribution"
        if "model_contribution" in pivot.columns
        else "observable_evidence"
        if "observable_evidence" in pivot.columns
        else "reason_code"
    )
    pivot = pivot.sort_values(by=sort_column, ascending=True)
    labels = [humanize_token(code) for code in pivot["reason_code"]]
    figure = go.Figure()
    if "observable_evidence" in pivot.columns:
        figure.add_trace(
            go.Bar(
                y=labels,
                x=pivot["observable_evidence"],
                name="Observable evidence",
                orientation="h",
                marker_color=LINE,
            )
        )
    if "model_contribution" in pivot.columns:
        figure.add_trace(
            go.Bar(
                y=labels,
                x=pivot["model_contribution"],
                name="Model contribution",
                orientation="h",
                marker_color=ACCENT,
            )
        )
    figure.update_layout(
        **_layout("Reason codes on the alert queue"),
        barmode="group",
        xaxis={"title": "Alert count", "gridcolor": GRID},
        yaxis={"title": "", "automargin": True},
        legend={"orientation": "h", "y": 1.12},
    )
    return figure


def channel_share_figure(channels: pd.DataFrame) -> go.Figure:
    """Confirmed-fraud share by channel with counts available in the table."""
    if channels.empty:
        return _empty("No channel rows.")
    ordered = channels.sort_values("confirmed_fraud", ascending=True)
    figure = go.Figure(
        go.Bar(
            y=[humanize_token(value) for value in ordered["channel"]],
            x=ordered["confirmed_share_percent"].astype(float),
            orientation="h",
            marker_color=LINE,
            name="Confirmed share (%)",
        )
    )
    figure.update_layout(
        **_layout("Simulated confirmed share by channel"),
        xaxis={"title": "Confirmed share (%)", "gridcolor": GRID},
        yaxis={"title": "", "automargin": True},
        showlegend=False,
    )
    return figure


def typology_figure(typologies: pd.DataFrame) -> go.Figure:
    """Confirmed-fraud typology counts."""
    if typologies.empty:
        return _empty("No typology rows.")
    ordered = typologies.sort_values("confirmed_count", ascending=True)
    figure = go.Figure(
        go.Bar(
            y=[humanize_token(value) for value in ordered["typology"]],
            x=ordered["confirmed_count"],
            orientation="h",
            marker_color=LINE,
            name="Confirmed count",
        )
    )
    figure.update_layout(
        **_layout("Simulated confirmed fraud by typology"),
        xaxis={"title": "Count", "gridcolor": GRID},
        yaxis={"title": "", "automargin": True},
        showlegend=False,
    )
    return figure


def activity_heatmap_figure(heat: pd.DataFrame) -> go.Figure:
    """Hour-by-weekday transaction counts."""
    if heat.empty:
        return _empty("No heatmap rows.")
    matrix = heat.pivot_table(
        index="weekday",
        columns="hour",
        values="transactions",
        fill_value=0,
    ).reindex(index=range(7), columns=range(24), fill_value=0)
    figure = go.Figure(
        go.Heatmap(
            z=matrix.values,
            x=[str(hour) for hour in matrix.columns],
            y=[WEEKDAYS[index] for index in matrix.index],
            colorscale=[
                [0.0, TOKENS["background"]],
                [0.35, TOKENS["surface"]],
                [0.7, TOKENS["accent"]],
                [1.0, TOKENS["accent_muted"]],
            ],
            colorbar={"title": "Tx"},
            hovertemplate="Weekday %{y}<br>Hour %{x}<br>Transactions %{z}<extra></extra>",
        )
    )
    figure.update_layout(
        **_layout("Activity by hour and weekday"),
        xaxis={"title": "Hour (0–23)"},
        yaxis={"title": ""},
    )
    return figure


def model_metric_figure(
    comparison: pd.DataFrame,
    metric: str,
    title: str,
    selected_model: str | None = None,
) -> go.Figure:
    """Grouped bars for one metric before and after augmentation."""
    if comparison.empty or metric not in comparison.columns:
        return _empty(f"No values for {metric}.")
    before = comparison[comparison["stage"] == "before_augmentation"]
    after = comparison[comparison["stage"] == "after_augmentation"]
    models = sorted(set(comparison["model"].tolist()))
    labels = [humanize_token(name) for name in models]
    figure = go.Figure()
    figure.add_trace(
        go.Bar(
            x=labels,
            y=[_lookup(before, model, metric) for model in models],
            name="Before augmentation",
            marker_color=[
                LINE if model == selected_model else TOKENS["secondary"] for model in models
            ],
        )
    )
    figure.add_trace(
        go.Bar(
            x=labels,
            y=[_lookup(after, model, metric) for model in models],
            name="After augmentation",
            marker_color=[
                ACCENT if model == selected_model else TOKENS["text_muted"] for model in models
            ],
        )
    )
    figure.update_layout(
        **_layout(title),
        barmode="group",
        yaxis={
            "title": COLUMN_LABELS.get(metric, humanize_token(metric) or metric),
            "gridcolor": GRID,
        },
        xaxis={"title": ""},
        legend={"orientation": "h", "y": 1.12},
    )
    return figure


def _lookup(frame: pd.DataFrame, model: str, metric: str) -> float:
    rows = frame.loc[frame["model"] == model, metric]
    if rows.empty:
        return float("nan")
    value = rows.iloc[0]
    if value is None or pd.isna(value):
        return float("nan")
    return float(value)


def _layout(title: str) -> dict[str, object]:
    return plotly_layout(title)


def _empty(message: str) -> go.Figure:
    figure = go.Figure()
    figure.add_annotation(text=message, showarrow=False, font={"color": FONT})
    figure.update_layout(**_layout(""), xaxis={"visible": False}, yaxis={"visible": False})
    return figure
