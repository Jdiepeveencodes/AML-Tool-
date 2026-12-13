"""Charts for one training experiment. Values come from stored measurements."""

from __future__ import annotations

import plotly.graph_objects as go

from sentinel.dashboard.theme import TOKENS, plotly_layout

_GRID = TOKENS["grid"]


def confusion_figure(matrix: dict[str, int]) -> go.Figure:
    """Two-by-two counts from one scored population."""
    z_values = [
        [matrix["true_negative"], matrix["false_positive"]],
        [matrix["false_negative"], matrix["true_positive"]],
    ]
    figure = go.Figure(
        go.Heatmap(
            z=z_values,
            x=["Predicted legitimate", "Predicted fraud"],
            y=["Observed legitimate", "Observed confirmed fraud"],
            text=z_values,
            texttemplate="%{text}",
            colorscale=[[0, TOKENS["background"]], [1, TOKENS["accent"]]],
            showscale=False,
        )
    )
    figure.update_layout(**plotly_layout("Confusion matrix"))
    return figure


def curve_figure(
    points: list[dict[str, float]],
    title: str,
    x_title: str,
    y_title: str,
) -> go.Figure:
    """A stored validation curve. An empty list stays an empty chart."""
    if not points:
        figure = go.Figure()
        figure.update_layout(**plotly_layout(title))
        return figure
    figure = go.Figure(
        go.Scatter(
            x=[point["x"] for point in points],
            y=[point["y"] for point in points],
            mode="lines",
            line={"color": TOKENS["accent"]},
        )
    )
    figure.update_layout(
        **plotly_layout(title),
        xaxis={"title": x_title, "gridcolor": _GRID, "range": [0, 1]},
        yaxis={"title": y_title, "gridcolor": _GRID, "range": [0, 1]},
    )
    return figure


def importance_figure(rows: list[dict[str, object]]) -> go.Figure:
    """Signed logistic coefficients or forest importances."""
    if not rows:
        figure = go.Figure()
        figure.update_layout(**plotly_layout("Feature importance"))
        return figure
    ordered = list(reversed(rows))
    figure = go.Figure(
        go.Bar(
            x=[float(row["value"]) for row in ordered],
            y=[str(row["feature"]) for row in ordered],
            orientation="h",
            marker_color=TOKENS["accent"],
        )
    )
    figure.update_layout(
        **plotly_layout("Feature importance"),
        xaxis={"title": "Coefficient or importance", "gridcolor": _GRID},
    )
    return figure


def recall_comparison_figure(rows: list[dict[str, object]]) -> go.Figure:
    """Validation recall against false-positive rate for compatible experiments."""
    figure = go.Figure(
        go.Scatter(
            x=[float(row["false_positive_rate"]) for row in rows],
            y=[float(row["recall"]) for row in rows],
            mode="markers+text",
            text=[str(row["name"]) for row in rows],
            textposition="top center",
            marker={"color": TOKENS["accent"], "size": 10},
        )
    )
    figure.update_layout(
        **plotly_layout("Validation recall and false-positive rate"),
        xaxis={"title": "False-positive rate", "gridcolor": _GRID},
        yaxis={"title": "Recall", "gridcolor": _GRID},
    )
    return figure
