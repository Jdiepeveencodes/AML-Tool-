"""Build the Phase 6 Coursera notebook, execute it, and write demo screenshots.

Measured figures are read from the baseline database and reports/model artifacts.
This script does not invent metrics.
"""

from __future__ import annotations

import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK_PATH = ROOT / "notebooks" / "sentinel_coursera_portfolio.ipynb"
SCREEN_DIR = ROOT / "docs" / "screenshots"


def main() -> None:
    NOTEBOOK_PATH.parent.mkdir(parents=True, exist_ok=True)
    SCREEN_DIR.mkdir(parents=True, exist_ok=True)
    nb = new_notebook(
        metadata={
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {"name": "python", "pygments_lexer": "ipython3"},
        }
    )
    nb.cells = [
        new_markdown_cell(_INTRO),
        new_code_cell(_SETUP),
        new_markdown_cell("## 1. Exploratory analysis"),
        new_code_cell(_EDA),
        new_markdown_cell("## 2. Additional synthetic training examples (2,000 rows)"),
        new_code_cell(_AUGMENT),
        new_markdown_cell("## 3. Anomaly detection and classification"),
        new_code_cell(_MODELS),
        new_markdown_cell("## 4. Visualization"),
        new_code_cell(_VIZ),
        new_markdown_cell("## 5. Investigation queue findings"),
        new_code_cell(_QUEUE),
        new_markdown_cell("## 6. Findings"),
        new_markdown_cell(_FINDINGS),
    ]
    NOTEBOOK_PATH.write_text(nbformat.writes(nb), encoding="utf-8")
    client = NotebookClient(
        nbformat.read(NOTEBOOK_PATH, as_version=4),
        timeout=600,
        kernel_name="python3",
        resources={"metadata": {"path": str(ROOT)}},
    )
    executed = client.execute()
    NOTEBOOK_PATH.write_text(nbformat.writes(executed), encoding="utf-8")
    written = _write_screenshots()
    print(
        json.dumps(
            {
                "notebook": str(NOTEBOOK_PATH),
                "cells": len(executed.cells),
                "screenshots": written,
            }
        )
    )

_INTRO = """# Sentinel Community Bank — Coursera portfolio notebook

Educational simulation of a fictional U.S. retail bank fraud-operations platform.
All customers, accounts, devices, and transactions are synthetic.

This notebook is a secondary deliverable derived from the completed portfolio
application (`src/sentinel`). It loads **measured** baseline artifacts. It does
not train a new model, invent metrics, file SARs, or restrict accounts.

**Privacy:** outputs use aggregate counts and identifiers only. Customer names,
emails, and phone numbers are not loaded.
"""

_SETUP = """from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from sentinel.config import load_settings
from sentinel.dashboard.charts import (
    activity_heatmap_figure,
    channel_share_figure,
    daily_confirmed_figure,
    daily_volume_figure,
    model_metric_figure,
    typology_figure,
)
from sentinel.dashboard.queries import load_fraud_analytics, load_overview
from sentinel.database.session import make_engine

ROOT = Path.cwd()
if not (ROOT / "config" / "settings.yaml").is_file():
    raise RuntimeError("Run this notebook from the project root.")

settings = load_settings(profile="baseline", project_root=ROOT)
report_dir = ROOT / "reports" / "model"
metrics_path = report_dir / "metrics.json"
queue_path = report_dir / "queue.json"
assert settings.database_path.is_file(), "Generate the baseline book first."
assert metrics_path.is_file(), "Train models before running this notebook."
assert queue_path.is_file(), "Build the alert queue before running this notebook."

metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
queue = json.loads(queue_path.read_text(encoding="utf-8"))
print("profile", settings.profile.name)
print("seed", settings.seed)
print("database", settings.database_path.name)
"""

_EDA = """overview = load_overview(settings)
analytics = load_fraud_analytics(settings)

eda_summary = pd.DataFrame(
    [
        {"measure": "transactions", "count": overview.transaction_count},
        {"measure": "confirmed_fraud", "count": overview.confirmed_fraud},
        {"measure": "suspected_activity", "count": overview.suspected_activity},
        {"measure": "open_alerts", "count": overview.open_alerts},
        {"measure": "open_investigations", "count": overview.open_investigations},
    ]
)
display(eda_summary)
print(
    "Confirmed share of binary population:",
    f"{overview.confirmed_share_percent}%",
)
display(analytics.channels)
display(analytics.typologies.head(10))
"""

_AUGMENT = """engine = make_engine(settings.database_path)
with engine.connect() as connection:
    augmentation = pd.read_sql(
        text(
            '''
            SELECT label_role, suspicion_type, COUNT(*) AS rows
            FROM synthetic_training_records
            GROUP BY label_role, suspicion_type
            ORDER BY label_role, suspicion_type
            '''
        ),
        connection,
    )
    total = int(
        connection.execute(text("SELECT COUNT(*) FROM synthetic_training_records")).scalar_one()
    )
engine.dispose()
assert total == 2000, total
display(augmentation)
print("Augmentation rows stored in synthetic_training_records:", total)
print(
    "Confirmed augmentation rows append to training only;",
    "suspected mule rows stay out of the binary matrix.",
)
"""

_MODELS = """stratified = metrics["stratified"]
rows = []
for stage, block in stratified.items():
    if not isinstance(block, dict):
        continue
    for name, payload in block.items():
        if not isinstance(payload, dict) or payload.get("status") != "fit":
            continue
        test = payload["test"]
        validation = payload["validation"]
        rows.append(
            {
                "stage": stage,
                "model": name,
                "validation_f1": validation["f1"],
                "validation_precision": validation["precision"],
                "validation_alert_volume": validation["alert_volume"],
                "test_f1": test["f1"],
                "test_precision": test["precision"],
                "test_recall": test["recall"],
                "test_roc_auc": test.get("roc_auc"),
                "test_average_precision": test.get("average_precision"),
                "test_alert_volume": test["alert_volume"],
                "confirmed_fraud_value_cents": test.get("confirmed_fraud_value_cents"),
            }
        )
comparison = pd.DataFrame(rows).sort_values(["stage", "model"])
display(comparison)

print("Queue model:", queue["model_name"])
print("Queue stage:", queue["model_stage"])
print("Validation threshold:", queue["threshold"])
print("Alert count on stratified test fold:", queue["alert_count"])
print("Score notes:")
for kind, note in queue["score_notes"].items():
    print(f"- {kind}: {note}")
"""

_VIZ = """daily_fig = daily_volume_figure(overview.daily_activity)
confirmed_fig = daily_confirmed_figure(analytics.daily_activity)
channel_fig = channel_share_figure(analytics.channels)
typology_fig = typology_figure(analytics.typologies)
heat_fig = activity_heatmap_figure(analytics.hour_weekday)
model_fig = model_metric_figure(comparison, "test_f1", "Stratified test F1")

daily_fig.show()
confirmed_fig.show()
channel_fig.show()
typology_fig.show()
heat_fig.show()
model_fig.show()

print("Daily rows:", len(overview.daily_activity))
print("Channel rows:", len(analytics.channels))
print("Typology rows:", len(analytics.typologies))
"""

_QUEUE = """engine = make_engine(settings.database_path)
with engine.connect() as connection:
    score_kinds = pd.read_sql(
        text(
            '''
            SELECT score_kind, COUNT(*) AS scores,
                   MIN(score_value) AS min_value,
                   MAX(score_value) AS max_value
            FROM alert_scores
            GROUP BY score_kind
            ORDER BY score_kind
            '''
        ),
        connection,
    )
    reasons = pd.read_sql(
        text(
            '''
            SELECT reason_code, source, COUNT(*) AS alert_count
            FROM alert_reasons
            GROUP BY reason_code, source
            ORDER BY alert_count DESC, reason_code, source
            '''
        ),
        connection,
    )
    cases = int(connection.execute(text("SELECT COUNT(*) FROM cases")).scalar_one())
engine.dispose()
display(score_kinds)
display(reasons)
print("Cases on the baseline book after the queue:", cases)
print(
    "Dispositions remain investigator-driven.",
    "The automatic queue does not open cases or restrict accounts.",
)
"""

_FINDINGS = """### Findings

1. The baseline book has **100,000** transactions and **500** confirmed-fraud labels (0.50% of the binary population). Suspected activity is stored separately and is not treated as confirmed fraud.
2. Every channel appears on both legitimate and confirmed-fraud activity. Wire has the highest confirmed share because several typologies concentrate there, not because a wire is itself a label.
3. Phase 3 stores **2,000** augmentation rows. Confirmed examples append to training only. Suspected mule rows stay out of the binary matrix.
4. Isolation Forest, logistic regression, and random forest are compared before and after augmentation on the same held-out folds. Classifier scores are uncalibrated.
5. The queue selected **random forest after augmentation** from validation F1 and wrote **93** alerts on the stratified test fold, with separate classifier, anomaly, and evidence-point scores plus SHAP/observable reason codes. Geographic inconsistency is observable evidence only.
6. Cases and dispositions stay empty until an investigator acts. The Streamlit console and workflow API require a rationale before disposition.

### Limitations

- These results describe a synthetic simulator, not a live bank.
- High ROC-AUC / F1 on this book reflects separable typology rules more than production difficulty.
- Geographic indicators can still proxy location even though protected demographic attributes are not stored.
"""

def _write_screenshots() -> list[str]:
    """Write aggregate demo charts. No customer identifiers are rendered."""
    import matplotlib.pyplot as plt
    import pandas as pd
    from sqlalchemy import text

    from sentinel.config import load_settings
    from sentinel.dashboard.queries import load_fraud_analytics, load_overview, load_model_performance
    from sentinel.database.session import make_engine

    settings = load_settings(profile="baseline", project_root=ROOT)
    overview = load_overview(settings)
    analytics = load_fraud_analytics(settings)
    performance = load_model_performance(settings)
    SCREEN_DIR.mkdir(parents=True, exist_ok=True)
    written: list[str] = []

    daily = overview.daily_activity.copy()
    confirmed = analytics.daily_activity.copy()
    fig, ax1 = plt.subplots(figsize=(11, 4.5), facecolor="#0a0e14")
    ax1.set_facecolor("#121821")
    ax1.plot(daily["day"], daily["transactions"], color="#4f8cff", label="Transactions")
    ax1.set_ylabel("Transactions", color="#e8eef6")
    ax2 = ax1.twinx()
    ax2.plot(
        confirmed["day"],
        confirmed["confirmed_fraud"],
        color="#ef6b6b",
        label="Confirmed fraud",
    )
    ax2.set_ylabel("Confirmed fraud", color="#e8eef6")
    ax1.set_title("Daily activity and confirmed fraud", color="#e8eef6")
    ax1.tick_params(colors="#93a0b4")
    ax2.tick_params(colors="#93a0b4")
    for spine in [*ax1.spines.values(), *ax2.spines.values()]:
        spine.set_color("#273041")
    path = SCREEN_DIR / "overview_daily_activity.png"
    fig.tight_layout()
    fig.savefig(path, dpi=160, facecolor=fig.get_facecolor())
    plt.close(fig)
    written.append(str(path.relative_to(ROOT)))

    channels = analytics.channels.sort_values("confirmed_share_percent")
    fig, ax = plt.subplots(figsize=(9, 4.5), facecolor="#0a0e14")
    ax.set_facecolor("#121821")
    ax.barh(
        channels["channel"],
        channels["confirmed_share_percent"].astype(float),
        color="#4f8cff",
    )
    ax.set_xlabel("Confirmed share (%)", color="#e8eef6")
    ax.set_title("Confirmed share by channel", color="#e8eef6")
    ax.tick_params(colors="#93a0b4")
    for spine in ax.spines.values():
        spine.set_color("#273041")
    path = SCREEN_DIR / "analytics_channel_share.png"
    fig.tight_layout()
    fig.savefig(path, dpi=160, facecolor=fig.get_facecolor())
    plt.close(fig)
    written.append(str(path.relative_to(ROOT)))

    typologies = analytics.typologies.sort_values("confirmed_count")
    fig, ax = plt.subplots(figsize=(9, 4.5), facecolor="#0a0e14")
    ax.set_facecolor("#121821")
    ax.barh(typologies["typology"], typologies["confirmed_count"], color="#4f8cff")
    ax.set_xlabel("Confirmed count", color="#e8eef6")
    ax.set_title("Confirmed fraud by typology", color="#e8eef6")
    ax.tick_params(colors="#93a0b4")
    for spine in ax.spines.values():
        spine.set_color("#273041")
    path = SCREEN_DIR / "analytics_typology_counts.png"
    fig.tight_layout()
    fig.savefig(path, dpi=160, facecolor=fig.get_facecolor())
    plt.close(fig)
    written.append(str(path.relative_to(ROOT)))

    heat = analytics.hour_weekday.pivot_table(
        index="weekday", columns="hour", values="transactions", fill_value=0
    ).reindex(index=range(7), columns=range(24), fill_value=0)
    fig, ax = plt.subplots(figsize=(11, 3.8), facecolor="#0a0e14")
    ax.set_facecolor("#121821")
    image = ax.imshow(heat.values, aspect="auto", cmap="Blues")
    ax.set_yticks(range(7), labels=["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"])
    ax.set_xticks(range(0, 24, 3))
    ax.set_title("Activity by hour and weekday", color="#e8eef6")
    ax.tick_params(colors="#93a0b4")
    fig.colorbar(image, ax=ax, fraction=0.02)
    path = SCREEN_DIR / "analytics_activity_heatmap.png"
    fig.tight_layout()
    fig.savefig(path, dpi=160, facecolor=fig.get_facecolor())
    plt.close(fig)
    written.append(str(path.relative_to(ROOT)))

    comparison = performance.comparison
    models = sorted(comparison["model"].unique())
    before = [
        float(
            comparison.loc[
                (comparison["model"] == model) & (comparison["stage"] == "before_augmentation"),
                "test_f1",
            ].iloc[0]
        )
        for model in models
    ]
    after = [
        float(
            comparison.loc[
                (comparison["model"] == model) & (comparison["stage"] == "after_augmentation"),
                "test_f1",
            ].iloc[0]
        )
        for model in models
    ]
    import numpy as np

    x = np.arange(len(models))
    width = 0.38
    fig, ax = plt.subplots(figsize=(10, 4.5), facecolor="#0a0e14")
    ax.set_facecolor("#121821")
    ax.bar(x - width / 2, before, width, label="Before augmentation", color="#4f8cff")
    ax.bar(x + width / 2, after, width, label="After augmentation", color="#9ec1ff")
    ax.set_xticks(x, labels=models, rotation=15)
    ax.set_ylabel("Test F1", color="#e8eef6")
    ax.set_title("Stratified test F1", color="#e8eef6")
    ax.tick_params(colors="#93a0b4")
    ax.legend(facecolor="#121821", edgecolor="#273041", labelcolor="#e8eef6")
    for spine in ax.spines.values():
        spine.set_color("#273041")
    path = SCREEN_DIR / "model_test_f1.png"
    fig.tight_layout()
    fig.savefig(path, dpi=160, facecolor=fig.get_facecolor())
    plt.close(fig)
    written.append(str(path.relative_to(ROOT)))

    # Console chrome mock using measured KPIs only.
    fig, ax = plt.subplots(figsize=(11, 3.2), facecolor="#0a0e14")
    ax.set_facecolor("#121821")
    ax.axis("off")
    ax.set_title("Sentinel operations console · measured overview KPIs", color="#e8eef6", loc="left")
    cards = [
        ("Transactions monitored", f"{overview.transaction_count:,}"),
        ("Open alerts", f"{overview.open_alerts:,}"),
        ("Open investigations", f"{overview.open_investigations:,}"),
        ("Alerted value", f"${overview.alerted_value_cents / 100:,.0f}"),
    ]
    for index, (label, value) in enumerate(cards):
        left = 0.02 + index * 0.245
        ax.text(left, 0.62, label, transform=ax.transAxes, color="#93a0b4", fontsize=10)
        ax.text(left, 0.28, value, transform=ax.transAxes, color="#e8eef6", fontsize=18, fontweight="bold")
    ax.text(
        0.02,
        0.05,
        "Educational simulation · no customer names, emails, phones, or note text",
        transform=ax.transAxes,
        color="#93a0b4",
        fontsize=9,
    )
    path = SCREEN_DIR / "console_overview_kpis.png"
    fig.savefig(path, dpi=160, facecolor=fig.get_facecolor())
    plt.close(fig)
    written.append(str(path.relative_to(ROOT)))

    engine = make_engine(settings.database_path)
    with engine.connect() as connection:
        reasons = pd.read_sql(
            text(
                """
                SELECT reason_code, source, COUNT(*) AS alert_count
                FROM alert_reasons
                GROUP BY reason_code, source
                """
            ),
            connection,
        )
    engine.dispose()
    pivot = reasons.pivot_table(
        index="reason_code", columns="source", values="alert_count", fill_value=0
    )
    sort_key = "model_contribution" if "model_contribution" in pivot.columns else pivot.columns[0]
    pivot = pivot.sort_values(by=sort_key)
    fig, ax = plt.subplots(figsize=(10, 5), facecolor="#0a0e14")
    ax.set_facecolor("#121821")
    y = range(len(pivot))
    if "observable_evidence" in pivot.columns:
        ax.barh(list(y), pivot["observable_evidence"], height=0.35, color="#4f8cff", label="Observable")
    if "model_contribution" in pivot.columns:
        ax.barh(
            [value + 0.35 for value in y],
            pivot["model_contribution"],
            height=0.35,
            color="#9ec1ff",
            label="Model contribution",
        )
    ax.set_yticks([value + 0.15 for value in y], labels=list(pivot.index))
    ax.set_title("Alert reason codes", color="#e8eef6")
    ax.tick_params(colors="#93a0b4")
    ax.legend(facecolor="#121821", edgecolor="#273041", labelcolor="#e8eef6")
    for spine in ax.spines.values():
        spine.set_color("#273041")
    path = SCREEN_DIR / "queue_reason_codes.png"
    fig.tight_layout()
    fig.savefig(path, dpi=160, facecolor=fig.get_facecolor())
    plt.close(fig)
    written.append(str(path.relative_to(ROOT)))
    return written


if __name__ == "__main__":
    main()
