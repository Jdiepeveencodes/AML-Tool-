# Architecture

Sentinel is a fictional retail-bank fraud simulation. Phase 1 builds the synthetic book, the relational store, and the checks that keep that book honest. Later phases add features, models, investigations, and a dashboard.

## Runtime

```text
config/settings.yaml
        |
        v
sentinel.config.load_settings
        |
        v
sentinel.data.world.build_world
        |
        v
sentinel.data.activity.build_activity
        |
        v
sentinel.data.ledger.post_ledger
        |
        v
sentinel.data.validate.validate_frames
        |
        v
SQLite + CSV export
        |
        v
sentinel.data.validate.validate_database
```

World generation and transaction generation each construct their own NumPy generator from the configured seed. Faker is seeded only while names and merchant names are created. The simulation clock is `project.simulation_end` minus `period_days`. It does not read the wall clock.

## Packages

| Package | Phase 1 responsibility |
|---|---|
| `sentinel.config` | Load and validate YAML profiles. |
| `sentinel.data` | Build customers, activity, labels, and integrity checks. |
| `sentinel.database` | SQLAlchemy schema, bulk insert, CSV export. |
| `sentinel.analysis` | Describe distributions, imbalance, typologies, and data quality. Phase 2. |
| `sentinel.features` | Point-in-time behavioral features. Phase 3. |
| `sentinel.ml` | Splits, augmentation, model comparison, and metrics. Phase 3. |
| `sentinel.risk` | Evidence points, SHAP contributions, and the alert queue. Phase 4. |
| `sentinel.investigations` | Investigator case lifecycle. Phase 4. |
| `sentinel.dashboard` | Measured console queries, chart builders, and workflow wrappers. Phase 5. |

Presentation code lives in `dashboard/app.py` and calls `src/sentinel`. Business rules stay under `src/sentinel`.

## Relational model

```mermaid
erDiagram
    customers ||--o{ accounts : owns
    customers ||--o{ devices : enrolls
    customers ||--o{ account_events : has
    accounts ||--o{ transactions : posts
    accounts ||--o{ account_events : has
    merchants ||--o{ transactions : accepts
    counterparties ||--o{ transactions : receives
    counterparties ||--o{ account_events : payee
    devices ||--o{ transactions : used_by
    transactions ||--|| fraud_labels : labeled
    transactions ||--o{ alerts : may_raise
    accounts ||--o{ cases : investigated
    customers ||--o{ cases : investigated
    cases ||--o{ case_notes : contains
    cases ||--o{ case_evidence : contains
    cases ||--o{ alerts : groups
```

`fraud_labels` is the only table that stores ground truth for the baseline book. `python -m sentinel.ml.train` replaces `synthetic_training_records` with the Phase 3 augmentation rows. Generation itself leaves that table empty. `python -m sentinel.risk.queue` writes alerts, alert scores, and alert reasons for the held-out test fold. It leaves cases, notes, and evidence empty. `audit_events` stores the generation row and, after the queue runs, an `alerts_generated` row.

Money is integer cents. SQLite foreign keys are enabled on every connection. Indexes cover account activity by time, transaction time, channel, devices by customer, and label role.

## Label roles

| `label_role` | `is_confirmed_fraud` | Typology | Suspicion |
|---|---|---|---|
| `legitimate` | 0 | null | `none` |
| `confirmed_fraud` | 1 | one of the seven transactional typologies | `none` |
| `suspected_activity` | 0 | null | mule, laundering, or other |

`binary_classification_labels` returns only legitimate and confirmed-fraud rows. Suspected activity is kept for investigation research and is not a negative or a positive class.

## Reproducibility

`python -m sentinel.data.generate --profile baseline` replaces `data/processed/sentinel.db` and rewrites `data/synthetic/*.csv`. Both paths are gitignored. The same seed and the pinned versions in `requirements.txt` reproduce the book. A dependency upgrade can change Faker names or NumPy draws, so regenerate after changing pins and do not treat an old database as current.

## What Phase 1 does not do

Phase 1 does not train a model, score alerts, open cases, explain a prediction with SHAP, or render a dashboard. It does not submit SARs or restrict accounts.

## What Phase 3 adds

`sentinel.features` builds one row per transaction from earlier posted activity, device enrollment, payees on file, and profile events at or before that timestamp. `sentinel.ml.train` splits the binary population, stores 2,000 augmentation records, fits four models, and writes metrics.

## What Phase 4 adds

`sentinel.risk.queue` loads the validation-selected supervised model and the Isolation Forest from the same stage. It scores the stratified test fold, keeps rows at or above the validation threshold, and stores a classifier score, an anomaly score, and integer evidence points on each alert. SHAP groups become `model_contribution` reasons. Observable flags become `observable_evidence` reasons. `sentinel.investigations.workflow` opens cases, attaches transactions at or before the alert time, and moves a case through triage, review, escalation, disposition, close, and reopen. A disposition requires an investigator and a rationale.

## What Phase 5 adds

`dashboard/app.py` is a Streamlit operations console. `sentinel.dashboard` loads overview KPIs, the alert queue, case workspaces, fraud analytics, and measured model metrics. Charts are Plotly figures paired with tables. Case actions go through the Phase 4 workflow wrappers. The console does not file SARs, restrict accounts, or invent metrics.

## What Phase 6 adds

`notebooks/sentinel_coursera_portfolio.ipynb` is the executed Coursera portfolio notebook. It covers exploratory analysis, the 2,000 augmentation rows, anomaly and supervised model comparison, visualization, queue findings, and limitations using measured baseline artifacts. `docs/investigation_model_evaluation_report.md` is the short investigation and model evaluation write-up. `docs/screenshots/` holds aggregate demonstration images without customer names, emails, phones, or note text. `scripts/build_phase6_portfolio.py` rebuilds the notebook outputs and screenshots.

## How the console runs

`python -m sentinel.launch` checks that the prebuilt book, `reports/model/metrics.json`, and `reports/model/queue.json` exist, then starts Streamlit. It does not generate data and does not train. `python -m sentinel.launch --local` binds to `127.0.0.1:8502` and sets `SENTINEL_DEMO=1`.

With demonstration mode on, each browser session gets an owner-only SQLite copy of the baseline book. Cases and notes stay in that copy. The shared book and the model reports stay read-only. Reset demonstration replaces the copy. A full browser reload starts a new copy, because the session id is Streamlit session state.

The book, the fitted pipelines, and `reports/**` are gitignored. A clone does not contain the snapshot the console serves.
