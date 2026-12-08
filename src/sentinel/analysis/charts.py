"""Aggregate Plotly charts for the exploratory report.

Chart text repeats the counts so a reader does not depend on color alone.
"""

from __future__ import annotations

from pathlib import Path

import plotly.graph_objects as go

from sentinel.analysis.explore import ExplorationReport


def write_charts(report: ExplorationReport, destination: Path) -> Path:
    """Write one self-contained HTML file and return its path."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    sections = [
        "<!DOCTYPE html>",
        "<html lang='en'>",
        "<head><meta charset='utf-8'><title>Sentinel exploratory analysis</title></head>",
        "<body>",
        "<h1>Sentinel Community Bank exploratory analysis</h1>",
        "<p>Fictional educational simulation. Counts are shown with rates. "
        "Suspected activity is not confirmed fraud and is excluded from the binary share.</p>",
        (
            f"<p>Transactions {report.transaction_count}. "
            f"Legitimate {report.legitimate}. "
            f"Confirmed fraud {report.confirmed_fraud} "
            f"({report.confirmed_share_of_binary_percent}% of the "
            f"{report.binary_population} binary rows). "
            f"Suspected activity {report.suspected_activity} "
            f"({report.suspected_share_of_book_percent}% of the book).</p>"
        ),
    ]
    figures = (
        _class_counts(report),
        _channels(report),
        _typologies(report),
        _daily_volume(report),
        _hours(report),
        _percentiles(report),
    )
    for index, figure in enumerate(figures):
        sections.append(figure.to_html(full_html=False, include_plotlyjs=(index == 0)))
    sections.append("</body></html>")
    destination.write_text("\n".join(sections), encoding="utf-8")
    return destination


def _class_counts(report: ExplorationReport) -> go.Figure:
    labels = ["Legitimate", "Confirmed fraud", "Suspected activity"]
    values = [report.legitimate, report.confirmed_fraud, report.suspected_activity]
    figure = go.Figure(
        data=[
            go.Bar(
                x=labels,
                y=values,
                text=[f"{value:,}" for value in values],
                textposition="outside",
                name="Transactions",
            )
        ]
    )
    figure.update_layout(
        title="Class counts",
        yaxis_title="Transactions",
        showlegend=False,
    )
    return figure


def _channels(report: ExplorationReport) -> go.Figure:
    channels = [row.channel for row in report.channels]
    figure = go.Figure()
    figure.add_bar(
        name="Legitimate",
        x=channels,
        y=[row.legitimate for row in report.channels],
        text=[f"{row.legitimate:,}" for row in report.channels],
        textposition="outside",
    )
    figure.add_bar(
        name="Confirmed fraud",
        x=channels,
        y=[row.confirmed_fraud for row in report.channels],
        text=[
            f"{row.confirmed_fraud:,} ({row.confirmed_share_percent}%)" for row in report.channels
        ],
        textposition="outside",
    )
    figure.add_bar(
        name="Suspected activity",
        x=channels,
        y=[row.suspected_activity for row in report.channels],
        text=[f"{row.suspected_activity:,}" for row in report.channels],
        textposition="outside",
    )
    figure.update_layout(
        barmode="group",
        title="Channel counts and confirmed-fraud share of that channel",
        yaxis_title="Transactions",
    )
    return figure


def _typologies(report: ExplorationReport) -> go.Figure:
    figure = go.Figure(
        data=[
            go.Bar(
                x=[row.typology for row in report.typologies],
                y=[row.count for row in report.typologies],
                text=[
                    f"{row.count:,} ({row.share_of_confirmed_percent}%)"
                    for row in report.typologies
                ],
                textposition="outside",
                name="Confirmed fraud",
            )
        ]
    )
    figure.update_layout(
        title="Confirmed-fraud typologies",
        yaxis_title="Confirmed-fraud transactions",
        showlegend=False,
    )
    return figure


def _daily_volume(report: ExplorationReport) -> go.Figure:
    figure = go.Figure(
        data=[
            go.Scatter(
                x=[day for day, _count in report.daily_counts],
                y=[count for _day, count in report.daily_counts],
                mode="lines+markers",
                name="Transactions",
            )
        ]
    )
    figure.update_layout(title="Daily transaction counts", yaxis_title="Transactions")
    return figure


def _hours(report: ExplorationReport) -> go.Figure:
    figure = go.Figure(
        data=[
            go.Bar(
                x=[f"{hour:02d}" for hour in range(24)],
                y=list(report.hour_counts),
                text=[f"{count:,}" for count in report.hour_counts],
                textposition="outside",
                name="Transactions",
            )
        ]
    )
    figure.update_layout(
        title="Transaction counts by hour",
        xaxis_title="Hour",
        yaxis_title="Transactions",
        showlegend=False,
    )
    return figure


def _percentiles(report: ExplorationReport) -> go.Figure:
    figure = go.Figure()
    for series, field in (("p50", "p50_cents"), ("p90", "p90_cents"), ("p99", "p99_cents")):
        figure.add_bar(
            name=series,
            x=[row.label_role for row in report.posted_debit_percentiles],
            y=[getattr(row, field) for row in report.posted_debit_percentiles],
            text=[f"{getattr(row, field):,}" for row in report.posted_debit_percentiles],
            textposition="outside",
        )
    figure.update_layout(
        barmode="group",
        title="Posted debit amount percentiles (cents)",
        yaxis_title="Cents",
    )
    return figure
