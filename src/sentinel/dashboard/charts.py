"""Plotly figures for the operations console. Each chart has a companion table."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

WEEKDAYS = ("Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat")

# Restrained navy palette with enough contrast on a dark console background.
LINE = "#4f8cff"
ACCENT = "#9ec1ff"
HOT = "#ef6b6b"
GRID = "#273041"
PAPER = "#121821"
FONT = "#e8eef6"


def daily_activity_figure(daily: pd.DataFrame) -> go.Figure:
    """Dual-series daily volume and confirmed-fraud counts."""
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
            fillcolor="rgba(79,140,255,0.16)",
        )
    )
    figure.add_trace(
        go.Scatter(
            x=daily["day"],
            y=daily["confirmed_fraud"],
            name="Confirmed fraud",
            mode="lines",
            line={"color": HOT, "width": 2},
            yaxis="y2",
        )
    )
    figure.update_layout(
        **_layout("Daily activity and confirmed fraud"),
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
    figure = go.Figure()
    if "observable_evidence" in pivot.columns:
        figure.add_trace(
            go.Bar(
                y=pivot["reason_code"],
                x=pivot["observable_evidence"],
                name="Observable evidence",
                orientation="h",
                marker_color=LINE,
            )
        )
    if "model_contribution" in pivot.columns:
        figure.add_trace(
            go.Bar(
                y=pivot["reason_code"],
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
            y=ordered["channel"],
            x=ordered["confirmed_share_percent"].astype(float),
            orientation="h",
            marker_color=LINE,
            text=ordered["confirmed_fraud"].astype(str) + " confirmed",
            textposition="outside",
            name="Confirmed share (%)",
        )
    )
    figure.update_layout(
        **_layout("Confirmed share by channel"),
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
            y=ordered["typology"],
            x=ordered["confirmed_count"],
            orientation="h",
            marker_color=LINE,
            name="Confirmed count",
        )
    )
    figure.update_layout(
        **_layout("Confirmed fraud by typology"),
        xaxis={"title": "Count", "gridcolor": GRID},
        yaxis={"title": "", "automargin": True},
        showlegend=False,
    )
    return figure


def activity_heatmap_figure(heat: pd.DataFrame) -> go.Figure:
    """Hour-by-weekday transaction counts."""
    if heat.empty:
        return _empty("No heatmap rows.")
    matrix = (
        heat.pivot_table(index="weekday", columns="hour", values="transactions", fill_value=0)
        .reindex(index=range(7), columns=range(24), fill_value=0)
    )
    figure = go.Figure(
        go.Heatmap(
            z=matrix.values,
            x=[str(hour) for hour in matrix.columns],
            y=[WEEKDAYS[index] for index in matrix.index],
            colorscale=[
                [0.0, "#0d1219"],
                [0.35, "#1b2a40"],
                [0.7, "#4f8cff"],
                [1.0, "#9ec1ff"],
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


def model_metric_figure(comparison: pd.DataFrame, metric: str, title: str) -> go.Figure:
    """Grouped bars for one metric before and after augmentation."""
    if comparison.empty or metric not in comparison.columns:
        return _empty(f"No values for {metric}.")
    before = comparison[comparison["stage"] == "before_augmentation"]
    after = comparison[comparison["stage"] == "after_augmentation"]
    models = sorted(set(comparison["model"].tolist()))
    figure = go.Figure()
    figure.add_trace(
        go.Bar(
            x=models,
            y=[_lookup(before, model, metric) for model in models],
            name="Before augmentation",
            marker_color=LINE,
        )
    )
    figure.add_trace(
        go.Bar(
            x=models,
            y=[_lookup(after, model, metric) for model in models],
            name="After augmentation",
            marker_color=ACCENT,
        )
    )
    figure.update_layout(
        **_layout(title),
        barmode="group",
        yaxis={"title": metric, "gridcolor": GRID},
        xaxis={"title": ""},
        legend={"orientation": "h", "y": 1.12},
    )
    return figure


def _lookup(frame: pd.DataFrame, model: str, metric: str) -> float:
    rows = frame.loc[frame["model"] == model, metric]
    if rows.empty:
        return 0.0
    value = rows.iloc[0]
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return 0.0
    return float(value)


def _layout(title: str) -> dict[str, object]:
    return {
        "title": {"text": title, "font": {"size": 14, "color": FONT}},
        "paper_bgcolor": PAPER,
        "plot_bgcolor": PAPER,
        "font": {"color": FONT, "size": 12},
        "margin": {"l": 60, "r": 40, "t": 48, "b": 40},
        "height": 320,
    }


def _empty(message: str) -> go.Figure:
    figure = go.Figure()
    figure.add_annotation(text=message, showarrow=False, font={"color": FONT})
    figure.update_layout(**_layout(""), xaxis={"visible": False}, yaxis={"visible": False})
    return figure
