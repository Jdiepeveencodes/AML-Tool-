# SENTINEL — Financial Crime Intelligence & Investigation Platform

Detect. Investigate. Explain.

Synthetic fraud-detection and investigation platform for **Sentinel Community Bank**, a fictional U.S. retail institution. The figures below are measured on the seed-42 book. They are not live-bank performance.

The bank's monitoring book mixes ordinary customer behavior with a small number of confirmed-fraud scenarios. Fraud is not marked by a single channel, amount, device, or decline reason. Confirmed fraud, legitimate activity, and suspected activity are separate labels. Suspected money mule activity and suspected money laundering are not treated as proved fraud.

This repository is an educational simulation. It is not production banking software. It does not connect to a live bank, file suspicious-activity reports, or restrict accounts. Do not load real customer data into it.

## Phase status

| Phase | Scope | Status |
|---|---|---|
| 1 | Synthetic book, schema, validation, tests | Complete |
| 2 | Exploratory analysis | Complete |
| 3 | Features, models, augmentation | Complete |
| 4 | Alerts, reason codes, cases | Complete |
| 5 | Streamlit operations dashboard | Complete |
| 6 | Coursera notebook and publication polish | Complete |
| 6B | Independent release audit | Complete |
| 6B.1 | Retrain and rebuild the queue without geography in model artifacts | Complete |
| 6C | Deployment preparation and demonstration sessions | Complete, not deployed |
| 6C.1 | Live HTTPS acceptance | Checked on a temporary URL. Durable host not provisioned |
| 6D | GitHub portfolio package | Public. Developer authorized publication |
| 6D.1 | LinkedIn and launch package | Earlier drafts stay canceled. A new post is for the developer to publish |
| 6E | Coursera notebook package | Executed. Not submitted |

The launch drafts are in [docs/portfolio/launch_package.md](docs/portfolio/launch_package.md). They are not posted. The developer later made this repository public and asked for a new LinkedIn post. That post does not revive the canceled drafts.

Portfolio documents, all from the measured book: [architecture](docs/architecture.md), [model card](docs/model_card.md), [case studies](docs/portfolio/case_studies.md), [demo script](docs/portfolio/demo_script.md), and [repository identity](docs/portfolio/repository_identity.md). The proposed public name `sentinel-financial-crime-intelligence` has not been applied.

Phase 1 writes the baseline book and the empty investigation tables. Phase 2 describes that book. Phase 3 trains and compares models on point-in-time features. Phase 4 scores the held-out test fold, writes alerts and reason codes, and provides the case workflow. Phase 5 is the Streamlit operations console. Phase 6 publishes the executed Coursera notebook, evaluation report, and aggregate screenshots. Measured results are in `docs/model_card.md` and `docs/investigation_workflow.md`. The queue does not assign dispositions.

## Baseline book

Generated with seed `42` and a window ending `2026-03-31T23:59:59`:

| | Count |
|---|---:|
| Customers | 5,000 |
| Transactions | 100,000 |
| Legitimate | 99,500 |
| Confirmed fraud | 500 |
| Suspected activity | 0 |

The test profile (50 customers, 500 transactions, 24 confirmed fraud, 16 suspected) is what `pytest` builds. Suspected-activity labels are implemented there. Training stores 2,000 extra typology rows, of which 1,750 confirmed examples are appended to the training matrix and 250 suspected mule examples are not.

Channels: debit card, ACH, wire, ATM, peer-to-peer, and mobile check deposit. Amounts and balances are integer cents.

## Setup

Requires Python 3.12. From this directory:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -e .
```

On macOS or Linux, activate with `source .venv/bin/activate` instead.

`requirements.txt` pins the versions used to generate the book. Changing NumPy or Faker can change the draw. Regenerate after a pin change.

## Tests

```powershell
pytest
```

The suite uses the test profile in a temporary directory. It checks configuration, cent-level posting, point-in-time indicators, label separation, reproducibility, foreign keys, CSV export, feature leakage, the train/validation/test split, and a small training run.

```powershell
ruff check src tests
```

## Generate data

```powershell
python -m sentinel.data.generate --profile test
python -m sentinel.data.generate --profile baseline
```

Outputs, all gitignored:

- `data/processed/sentinel.db`
- `data/synthetic/*.csv`

Generation validates balances, keys, timestamps, label roles, and behavior overlap before it returns. A failed check raises and does not leave a silent partial success. `--seed` overrides the YAML seed. `--skip-csv` skips the export.

## Exploratory analysis

After a book has been generated:

```powershell
python -m sentinel.analysis.explore --profile baseline
```

This writes `reports/eda/summary.json` and `reports/eda/eda.html`. Both are gitignored. The measured write-up is `docs/exploratory_analysis.md`. Charts show counts and rates. Suspected activity is reported separately from confirmed fraud.

## Train models

After the baseline book exists:

```powershell
python -m sentinel.ml.train --profile baseline
```

This writes `reports/model/metrics.json` and, by default, joblib pipelines under `reports/model/models/`. Both are gitignored. The command replaces rows in `synthetic_training_records`. It does not regenerate the ledger, write alerts, or write cases. The measured comparison is `docs/model_card.md`.

## Alert queue

After training:

```powershell
python -m sentinel.risk.queue --profile baseline
```

This scores the stratified test fold with the supervised model that won on validation. It writes open alerts, three score kinds, and reason codes, plus `reports/model/queue.json`. Alerts are gitignored with the database. The command does not open cases or set dispositions. Case transitions live in `sentinel.investigations.workflow` and are described in `docs/investigation_workflow.md`.

## Operations console

After the book, training, and alert queue exist:

```powershell
streamlit run dashboard/app.py
```

On Windows you can also double-click **Sentinel Operations Console** on the Desktop, or run `scripts\launch_sentinel_console.bat`. That launcher uses the project `.venv` and the shield icon in `docs/assets/sentinel.ico`.

The console is an educational financial-crimes UI: executive overview, alert queue, investigation workspace, fraud analytics, and model performance. It reads measured SQLite and `reports/model` figures through `src/sentinel/dashboard`. Investigation actions call the Phase 4 workflow. It does not file SARs or restrict accounts. Emails and phone numbers are not shown.

On macOS or Linux, `scripts/launch_sentinel_console.sh` starts the same console. The Windows launcher remains `scripts/launch_sentinel_console.bat`. Neither launcher trains a model. For local testing on this machine only, run `scripts/launch_sentinel_local.sh` or `python -m sentinel.launch --local`. That binds to `127.0.0.1:8502` and gives each browser a private copy of the book. It is not a public host. Deployment steps and the hosting recommendation are in `docs/release/deployment.md` and `docs/release/hosting_assessment.md`.

## Coursera notebook and portfolio materials

After the baseline book, training, and alert queue exist:

```powershell
python scripts/build_phase6_portfolio.py
```

This refreshes the executed notebook `notebooks/sentinel_coursera_portfolio.ipynb` and the aggregate images under `docs/screenshots/`. The short investigation and model evaluation write-up is `docs/investigation_model_evaluation_report.md`. The notebook loads measured artifacts; it does not invent metrics.

## Layout

`src/sentinel/data` generates the book. `src/sentinel/database` is the SQLite schema. `src/sentinel/dashboard` supplies console queries and actions. `config/settings.yaml` holds the profiles. `docs/` holds the specification, data dictionary, typology notes, governance notes, model card, evaluation report, and screenshots. `dashboard/app.py` is the Streamlit presentation layer. `notebooks/sentinel_coursera_portfolio.ipynb` is the Coursera portfolio notebook.

## License

MIT. See [LICENSE](LICENSE).
