# Development log

## Phase 1 plan

Build the fictional Sentinel book before any modeling.

1. Save the specification and persistent Cursor rules.
2. Add the repository layout, configuration, and SQLAlchemy schema.
3. Generate customers, accounts, merchants, devices, events, and transactions from a fixed seed.
4. Keep confirmed fraud, legitimate activity, and suspected activity in `fraud_labels` only.
5. Post balances in integer cents and reject a book that fails integrity checks.
6. Prove the path on the 500-transaction test profile, then generate the 100,000-transaction baseline.
7. Export CSV, document the schema, and leave alerts, cases, features, and models unpopulated.

Acceptance criteria are the Phase 1 list in `docs/project_specification.md`.

## Checklist

- [x] Repository structure
- [x] Cursor rules for phase control, engineering standards, and label separation
- [x] Configuration with test and baseline profiles
- [x] Relational schema and data dictionary
- [x] Reproducible generators
- [x] Unique primary keys and valid foreign keys
- [x] Balance reconciliation and declined rows that do not post
- [x] Timestamps inside the simulation window
- [x] Baseline count 100,000 with 500 confirmed fraud
- [x] Overlapping legitimate and fraudulent behavior
- [x] Labels stored apart from transaction columns
- [x] CSV export
- [x] Automated tests
- [x] README setup
- [x] Synthetic identifiers only

## Commands and results

Dependencies installed into `.venv` from `requirements.txt` (pandas 3.1.2, numpy 2.5.5, Faker 40.69.0, SQLAlchemy 2.1.10, PyYAML 6.0.4, pytest 9.2.0, ruff 0.17.6), then `python -m pip install -e .`.

```text
ruff check src tests
All checks passed!
```

```text
pytest -q
13 passed in 1.10s
```

```text
python -m sentinel.data.generate --profile baseline
generation_started {"profile": "baseline", "seed": 42, "transactions": 100000}
generation_completed {"checks": 11, "confirmed_fraud": 500, "csv_files": 14, "profile": "baseline", "transactions": 100000}
```

Measured from `data/processed/sentinel.db` after that run:

| Check | Result |
|---|---|
| Transactions | 100,000 |
| Legitimate | 99,500 |
| Confirmed fraud | 500 |
| Suspected activity | 0 |
| Customers / accounts / checking | 5,000 / 6,783 / 5,000 |
| `PRAGMA foreign_key_check` | no rows |
| Label columns on `transactions` | none |
| Protected-class columns | none |
| Emails at `@sentinel-community.test` | all |
| Phones with `555-010-` | all |
| Timestamp span | 2026-01-01 00:00:45 through 2026-03-22 23:59:59 |

The timestamp span above is from the first baseline build. The review section records the regenerated book.

Confirmed-fraud typology counts: card-not-present 120, account takeover 80, ACH fraud 80, ATM fraud 60, elder financial exploitation 60, wire transfer fraud 50, mobile deposit fraud 50.

Both classes use every channel: `ach`, `atm`, `debit_card`, `mobile_check_deposit`, `p2p`, `wire`.

The 11 persisted checks are counts, primary keys, foreign keys, balances, timestamps, labels, feature separation, synthetic identifiers, behavior overlap, shared attributes, and SQLite foreign keys.

## Known limitations

- The baseline book has no suspected-activity rows. The test profile has 16, and the label rules reject storing suspicion as confirmed fraud. Phase 3 owns the additional 2,000 training rows. `synthetic_training_records` is empty.
- Alerts, cases, notes, and evidence tables are empty. No scores or dispositions were invented.
- No model has been trained. `docs/model_card.md` does not report performance numbers.
- Legitimate and scenario timestamps share the full simulation window. An earlier build put every confirmed-fraud row on one second near 90 percent of the window, which identified fraud from the timestamp alone. That separator was removed during the Phase 1 review.
- Savings accounts are opened and reconciled, and they have no withdrawals in this phase.
- Opening balances are large enough that assigned declines, rather than overdrafts, create most non-posting rows. The ledger still declines an unfunded debit. A unit test covers that path.
- `dashboard/app.py` raises rather than showing a placeholder UI.

## Phase 1 independent review

Reviewed the Phase 1 book against `docs/project_specification.md` and the persistent Cursor rules. No Phase 2 work was started.

Corrected before the rerun:

- Confirmed-fraud and suspected rows now take distinct timestamps inside the same window as legitimate activity.
- Every checking account receives two payroll ACH credits from its payroll counterparty.
- A missing card device occurs on both legitimate and confirmed-fraud rows.
- Payee-on-file indicators count a counterparty only when the event is at or before the transaction.

```text
ruff check src tests
All checks passed!
```

```text
pytest -q
13 passed in 1.06s
```

```text
python -m sentinel.data.generate --profile baseline
generation_started {"profile": "baseline", "seed": 42, "transactions": 100000}
generation_completed {"checks": 11, "confirmed_fraud": 500, "csv_files": 14, "profile": "baseline", "transactions": 100000}
```

A second baseline run with seed 42 matched the first on `transactions.csv` and `fraud_labels.csv` (100,000 rows, 500 confirmed fraud).

Measured from that regenerated book:

| Check | Result |
|---|---|
| Transactions | 100,000 |
| Legitimate | 99,500 |
| Confirmed fraud | 500 |
| Suspected activity | 0 |
| Confirmed-fraud timestamps | 500 distinct values |
| Timestamp overlap | fraud spans 2026-01-01 05:13:02 through 2026-03-31 19:21:04, inside the legitimate span 2026-01-01 00:00:22 through 2026-03-31 23:58:37 |
| Payroll ACH credits | 5,000 checking accounts, minimum 2 |
| Null `device_id` | present on legitimate and confirmed fraud |
| Declined rows | 6, each with unchanged posted balance |
| Validation checks | 11, all passed |

Acceptance criteria: repository structure, configuration, documented schema, reproducible generation, unique primary keys, valid foreign keys, reconciled balances, in-window timestamps, 100,000 transactions, 500 confirmed fraud, overlapping behavior, labels off the transaction table, CSV export, executed tests, README setup, and synthetic identifiers are met.

Unresolved findings, none of which block Phase 1:

- Medium. Savings accounts open and reconcile, and they have no withdrawals.
- Medium. Seasonal spending and scheduled bill payments are not modeled. Bill pay occurs as random ACH debits.
- Medium. Case status tokens use `UNDER_REVIEW` rather than the specification's spaced label. The table is empty.
- Medium. The database does not constrain a declined row to keep `balance_before_cents` equal to `balance_after_cents`. Generation validation does.
- Medium. Balance validation stops after 20 row errors, so later current-balance messages can be noise once a book is already invalid.
- Medium. CI runs the 500-row profile. The 100,000-row count is checked by generation, not by an automated test.
- Low. Baseline declines are the three assigned shared reasons. `insufficient_funds` is covered by a unit test and does not appear in this book.
- Low. Masked account numbers repeat after account 10000. This book stays below that.
- Low. The amount-deviation diagnostic compares integer cents with a floating-point median.

Recommendation: GO for Phase 2 when the developer approves it. Do not start Phase 2 in this review.

## Phase 2 plan

Describe the generated book without training a model.

1. Measure class imbalance with counts and rates, excluding suspected activity from the binary share.
2. Summarize channels, confirmed-fraud typologies, amount percentiles, and the calendar.
3. Check data quality on the loaded book, without customer contact fields.
4. Write aggregate charts that repeat counts in text.
5. Lock the measures with tests on the small profile, then run the baseline book.

Acceptance criteria: distributions, imbalance, typologies, data-quality findings, and charts are produced from the generated book; suspected activity stays out of the confirmed-fraud rate; tests pass; no model is trained.

## Phase 2 results

`src/sentinel/analysis` loads the SQLite book, writes `reports/eda/summary.json` and `reports/eda/eda.html`, and records the measured narrative in `docs/exploratory_analysis.md`.

```text
ruff check src tests
All checks passed!
```

```text
pytest -q
18 passed in 1.83s
```

```text
python -m sentinel.analysis.explore --profile baseline
exploration_completed {"binary_population": 100000, "charts": "eda.html", "confirmed_fraud": 500, "suspected_activity": 0, "transactions": 100000}
```

Baseline confirmed fraud is 500 of 100,000 binary rows (0.50%). Wire carries 148 of the 500 confirmed rows and 1,755 legitimate rows (7.78% of wires). Posted-debit medians are 3,386 cents for legitimate activity and 19,200 cents for confirmed fraud. All ten quality checks passed. The chart file does not contain customer contact fields.

## Known limitations added in Phase 2

- Wire's confirmed share is higher than the card, ACH, ATM, and peer-to-peer shares. Both classes still use the channel.
- Confirmed posted debits are shifted toward larger amounts, and the legitimate tail reaches the confirmed median.
- The baseline book still has no suspected-activity rows. The test profile measures that exclusion: 16 suspected rows stay out of a 484-row binary population (24 / 484 = 4.96%).

## Phase 3 plan

Train on the existing baseline book. Do not start SHAP, reason codes, alerts, cases, or the dashboard.

1. Build point-in-time features from history known at each timestamp. Leave labels, raw customer ids, contact fields, segment, and raw state out of the matrix.
2. Split the baseline binary population before augmentation. Keep a stratified 20% test fold untouched, with validation inside the remaining 80%. Add a chronological split as a second evaluation.
3. Store 2,000 synthetic training records. Append only the 1,750 confirmed rows to the training matrix. Keep the 250 money-mule rows as suspected activity.
4. Fit a majority baseline, Isolation Forest, logistic regression, and a random forest. Fit scaling and one-hot encoding on each model's training rows. Choose thresholds on validation.
5. Compare supervised models before and after augmentation on the same test ids. Write measured metrics to the model card after the baseline command runs.

## Phase 3 results

`src/sentinel/features` builds the matrix. `src/sentinel/ml` splits, augments, fits, and writes `reports/model/metrics.json`. The narrative is `docs/model_card.md`.

```text
ruff check src tests
All checks passed!
```

```text
pytest -q
27 passed in 5.50s
```

```text
python -m sentinel.ml.train --profile baseline --n-estimators 100
training_completed {"binary_rows": 100000, "confirmed_augmentation": 1750, "mule_excluded": 250, "n_estimators": 100, "profile": "baseline"}
```

The command finished in about 18 seconds. Dependencies added for this phase: scikit-learn 1.9.1, scipy 1.18.1, joblib 1.6.0, threadpoolctl 3.8.0.

Stratified test, 20,000 rows, 100 confirmed, thresholds from validation:

| Model | Test F1 before | Test F1 after | Alerts before | Alerts after |
|---|---:|---:|---:|---:|
| Majority | 0.000000 | 0.000000 | 0 | 0 |
| Isolation Forest | 0.435644 | 0.529101 | 102 | 89 |
| Logistic regression | 0.947368 | 0.940594 | 109 | 102 |
| Random forest | 0.953846 | 0.944162 | 95 | 97 |

Majority accuracy on that fold is 0.995000. Random-forest ROC-AUC before augmentation is 0.999988. Full precision, recall, average precision, false-positive rate, confusion counts, precision at K, and fraud value in cents are in `docs/model_card.md`. Chronological evaluation is there as well. On that later window, augmentation raised logistic-regression F1 from 0.860558 to 0.870690 and lowered random-forest F1 from 0.968610 to 0.912134.

A second baseline command with the same seed produced the same metrics document.

## Known limitations added in Phase 3

- The typology rules are easy for a tree model to separate. A ROC-AUC near 1 describes this simulator, not a live portfolio.
- Adding 1,750 confirmed training rows did not raise stratified test F1 for logistic regression or the random forest.
- Classifier scores are uncalibrated. No operational risk score, SHAP value, alert, or case was written.
- The baseline book still has no suspected-activity rows. Mule examples exist only in `synthetic_training_records`.

## Phase 3 review

Independent review against specification sections 6, 8, and 9 and the Cursor rules. The suite before the correction was:

```text
pytest -q
25 passed in 4.45s
```

### Corrected

High. All 1,750 confirmed augmentation rows shared one template: `balance_before_cents` 1,000,000, prior posted-debit count 6, tenure 385 days, hour 15, and weekday 2. Posted debits did not reduce the balance, and those constants were model inputs. The population now goes through `post_ledger`. Labeled balances stay below the 1,000,000-cent opening, and tenure, hour, weekday, and prior-debit count vary. Typology signals are unchanged: mule rows stay suspected, and the confirmed counts stay 350, 400, 200, 250, 150, 200, and 200. The before-augmentation test metrics did not change. The after-augmentation metrics were remeasured and written into `docs/model_card.md`.

### Unresolved

- Medium. Random-forest ROC-AUC on the stratified test is 0.999988 before augmentation. The simulator's typology rules remain easy to separate from ordinary activity. Both classes still share channels. This is a property of the baseline book, not a training-code defect.
- Medium. Augmentation still does not raise stratified test F1 for logistic regression or the random forest.
- Low. 1,247 of 100,000 baseline rows share a timestamp with another row. The later `transaction_id` treats the earlier row at that same second as already known.
- Low. Phase 3 reuses the Phase 1 indicator flags as in-memory features. They are not columns on `transactions`. SHAP and reason codes remain Phase 4.
- Low. The comparison flag checks row counts and positive counts. It does not store the test id list.

No critical findings remain. No Phase 4 work was started.

### Acceptance

| Criterion | Status |
|---|---|
| Point-in-time features from section 8, without labels, raw customer ids, or protected attributes | Met |
| Original book split before augmentation: 80% development, 20% test, validation inside development | Met |
| Additional chronological evaluation | Met |
| 2,000 typology rows; 250 mules stored as suspected activity and excluded from the binary matrix | Met |
| Augmentation restricted to training, compared on the same evaluation rows | Met |
| Majority baseline, Isolation Forest, random forest, logistic regression | Met |
| Preprocessing fit on the training rows of each model | Met |
| Thresholds selected on validation | Met |
| Accuracy, precision, recall, F1, ROC-AUC, average precision, false-positive rate, confusion matrix, precision at K, alert volume, and fraud value in cents, from the baseline run | Met |
| Anomaly scores, uncalibrated classifier scores, and operational risk scores kept distinct | Met. Operational risk scores were not produced. |
| Overlapping legitimate and fraudulent behavior in the augmentation ledger | Met after the correction. The baseline overlap from Phase 1 is unchanged. |
| No SHAP, alerts, cases, or dashboard | Met |

### Tests after the correction

```text
ruff check src tests
All checks passed!
```

```text
pytest -q
27 passed in 5.50s
```

```text
python -m sentinel.ml.train --profile baseline --n-estimators 100
training_completed {"binary_rows": 100000, "confirmed_augmentation": 1750, "mule_excluded": 250, "n_estimators": 100, "profile": "baseline"}
```

The same command a second time produced the same metrics document.

Recommendation: GO for Phase 4 when the developer approves it. Do not start Phase 4 in this review.

## Phase 4 plan

Add the investigation workflow without opening the dashboard.

1. Choose the supervised alert model from validation F1 only.
2. Score the stratified test fold. Store a classifier score, an anomaly score, and integer evidence points as separate kinds.
3. Attach SHAP contributions and observable reason codes, and keep them distinct from dispositions.
4. Support the case lifecycle, escalation, and reopening. Require an investigator rationale before a disposition.
5. Do not file reports, restrict accounts, or treat suspected activity as confirmed fraud.

## Phase 4 results

`sentinel.risk` builds the queue. `sentinel.investigations.workflow` moves a case. The measured write-up is `docs/investigation_workflow.md`.

```text
ruff check src tests
All checks passed!
```

```text
pytest -q
32 passed, 1 warning in 7.44s
```

The warning is Python 3.12's deprecation of the default sqlite3 datetime adapter, raised through SQLAlchemy while binding a timestamp. The queue assertions passed.

```text
python -m sentinel.risk.queue --profile baseline
alerts_generated {"alert_count": 109, "model_name": "logistic_regression", "model_stage": "before_augmentation", "profile": "baseline", "test_rows": 20000}
```

The validation rule selected logistic regression before augmentation, threshold 0.9308466056539767. The 109 alerts match that model's stratified test alert volume. Cases, notes, and evidence remained empty. Classifier scores on the alerts run from 0.950301 to 1.0. Operational points run from 0 to 80 and are all integers. Account restriction and SAR filing are not implemented.

## Known limitations added in Phase 4

- The validation F1 of 0.99 reflects the separable simulator, so the alert threshold is high and the queue is small.
- Unusual frequency and amount-relative-to-balance did not fire as observable evidence on the 109 baseline alerts. SHAP still records model contributions for those feature groups.
- Suspected-activity rows are outside the stratified test fold, so the automatic queue does not include them.
- The sqlite3 datetime adapter warning is unresolved.

## Outstanding

Phase 5 has not been approved. Do not start the Streamlit dashboard until it is.

## Recommended commit message

```text
Score the held-out fold and keep dispositions for an investigator.

Write separate classifier, anomaly, and evidence scores with SHAP reason codes, and require a rationale before a case disposition.
```

## Independent Phase 4 review

Reviewed Phase 4 against `docs/project_specification.md` sections 9–11 and 14–18, the Phase 4 plan in this log, and the Cursor rules. Phase 5 was not started. `dashboard/app.py` still refuses to launch.

### Scope inspected

`src/sentinel/risk/` (`queue`, `select`, `explain`, `reasons`), `src/sentinel/investigations/workflow.py`, related constants and models, `tests/unit/test_phase4_rules.py`, `tests/integration/test_queue.py`, `docs/investigation_workflow.md`, `docs/model_card.md`, `docs/architecture.md`, `docs/governance.md`, and the baseline `reports/model/queue.json` / `metrics.json` alignment.

### Commands and results

```text
ruff check src tests
All checks passed!
```

Before corrections:

```text
pytest -q
32 passed, 1 warning in 7.17s
```

After High corrections:

```text
ruff check src tests
All checks passed!

pytest -q
32 passed, 1 warning in 6.70s
```

The warning remains Python 3.12's sqlite3 datetime adapter deprecation via SQLAlchemy.

Baseline reproducibility spot-check: `choose_alert_model` selects logistic regression before augmentation at threshold 0.9308466056539767; `queue.json` alert_count 109 matches that model's stratified test alert volume; 0 suspected-activity alerts; 0 cases; three score kinds present; operational points integer-valued in [0, 80] on the baseline book.

### Findings corrected in this review

| Severity | Finding | Correction |
|---|---|---|
| High | Linking a later same-account alert did not extend transaction evidence to that alert's timestamp, so the linked alert's own transaction could be missing from the case. | `_attach_history` skips duplicates; `link_alert` extends history to the linked alert time. Integration assertions added. |
| High | `docs/model_card.md` still claimed operational scores, SHAP, alerts, and cases were not produced, and that the run wrote no alerts. | Card status, score table, ethics, and limitations updated to the measured Phase 4 queue. |

### Unresolved findings

| Severity | Finding |
|---|---|
| Medium | `alerts.assigned_to` is never set by the workflow. Case ownership is only carried through audit `actor` fields. |
| Medium | No dedicated test re-runs the queue twice to assert identical alert ids; reproducibility is covered by the shared seed path and the metrics/queue volume match. |
| Medium | Disposition rationale is stored in `audit_events.details` (required for audit history). Application structured logs still omit note and rationale text. |
| Low | SQLite datetime adapter deprecation warning on the queue integration test. |
| Low | Phase 4 acceptance criteria lived in the plan bullets rather than a formal table until this review. |

No Critical findings remain.

### Acceptance criteria status

| Criterion | Status |
|---|---|
| Supervised alert model chosen from validation F1 only | Met |
| Stratified test fold scored; threshold from validation | Met |
| Classifier, anomaly, and operational scores stored separately with notes | Met |
| Observable reason codes and SHAP model contributions distinct from dispositions | Met |
| Case lifecycle NEW → TRIAGED → UNDER_REVIEW → DISPOSITIONED → CLOSED | Met |
| Escalation and reopening supported; disposition requires rationale | Met |
| Case fields: id, alerts, customer/account, history, evidence, notes, risk indicators, priority, rationale, timestamps, audit | Met |
| No automatic SAR, account restriction, or adverse customer decision | Met |
| Suspected activity not treated as confirmed fraud; not in the binary queue | Met |
| Ground truth remains in `fraud_labels` only | Met |
| Dashboard not implemented | Met |
| Meaningful automated tests executed | Met |

### Recommendation

**GO** for Phase 5 when the developer explicitly approves it. Do not start the Streamlit dashboard in this review.

## Phase 5 plan

Developer approved Phase 5 on 2026-12-08. Build the Streamlit operations console. Do not start Phase 6.

### Blockers checked

- Phase 4 queue, scores, reasons, and case workflow exist and tests pass.
- Plotly is already a dependency. Streamlit must be added.
- `dashboard/app.py` still refuses to launch and must be replaced with a real app that calls `src/sentinel`.
- Baseline DB, metrics, and queue artifacts are local/gitignored; the app must load measured figures or explain that the book is missing.

### Plan

1. Add a `sentinel.dashboard` package for read queries, Plotly chart builders, and thin wrappers around the investigation workflow.
2. Replace `dashboard/app.py` with a five-page Streamlit console: executive overview, alert queue, investigation workspace, fraud analytics, and model performance.
3. Keep business rules in `src/sentinel`. Presentation only renders and collects investigator input.
4. Show counts with rates, pair every chart with a table or text summary, and avoid color-only status cues.
5. Do not display emails or phone numbers. Do not log note text. Do not file SARs or restrict accounts.
6. Add tests for the query/action layer and update docs and Cursor rules.

### Acceptance criteria

- Five pages exist and launch through Streamlit.
- Overview, queue, analytics, and model pages use database or `reports/model` figures; no fabricated metrics.
- Investigation workspace opens cases, transitions, and notes only through `sentinel.investigations.workflow`.
- Disposition still requires a rationale; account status is unchanged by dashboard actions.
- Charts include a companion table or summary; transaction counts appear beside rates.
- Customer emails and phone numbers are not shown; structured logs omit note text.
- Automated tests cover query integrity and workflow wiring; the suite passes.
- Phase 6 notebook work is not started.

## Phase 5 results

`sentinel.dashboard` supplies measured queries, Plotly chart builders, and thin workflow wrappers. `dashboard/app.py` is the Streamlit console with five pages. Streamlit 1.68.0 was added to `requirements.txt` and `pyproject.toml`.

```text
ruff check src tests dashboard
All checks passed!
```

```text
pytest -q
34 passed, 2 warnings in 8.47s
```

The warnings are Python 3.12's sqlite3 datetime adapter deprecation via SQLAlchemy on the queue and dashboard integration tests.

### Acceptance status

| Criterion | Status |
|---|---|
| Five Streamlit pages | Met |
| Measured DB / report figures only | Met |
| Investigation actions via workflow | Met |
| Disposition requires rationale; no account restriction | Met |
| Charts paired with tables; counts with rates | Met |
| No emails or phones in console queries | Met |
| Automated tests pass | Met |
| Phase 6 not started | Met |

### Limitations

- The console needs a generated database and, for model performance and queue metadata, local `reports/model` artifacts.
- Streamlit dark styling is CSS-overridden; contrast depends on that theme.
- Note bodies are visible in the investigation workspace when present; application logs still omit note text.
- The sqlite3 datetime adapter warning remains.

### Outstanding

Phase 6 has not been approved. Do not start the Coursera notebook until it is.

### Recommended commit message

```text
Add the Streamlit operations console on measured Phase 4 data.

Keep queries and case actions in sentinel.dashboard so the presentation layer does not own business rules.
```

## Phase 6 plan

Developer approved Phase 6 on 2026-12-08 after Phase 5 review. Portfolio publication only. There is no later phase after this one.

### Blockers checked

- Phases 1–5 are complete: baseline book, EDA, models, alerts/cases, Streamlit console.
- Measured artifacts exist locally (`data/processed/sentinel.db`, `reports/model/metrics.json`, `reports/model/queue.json`) and are documented in `docs/`.
- `notebooks/` currently holds only `.gitkeep`. Jupyter is not yet a pinned dependency.
- No Coursera notebook or short investigation/model evaluation report exists yet.

### Plan

1. Add Jupyter execution dependencies required for Phase 6.
2. Author `notebooks/sentinel_coursera_portfolio.ipynb` covering exploratory analysis, the 2,000 augmentation rows, anomaly detection and classification, visualization, and findings.
3. Execute the notebook so outputs contain measured results (no fabricated metrics; no customer emails/phones/names).
4. Write a short investigation and model evaluation report under `docs/`.
5. Add portfolio demonstration screenshots without PII.
6. Update README, architecture notes, Cursor rules, and this log. Keep the existing test suite green.

### Acceptance criteria

- Executed Coursera notebook exists under `notebooks/` with non-empty outputs.
- Notebook sections cover EDA, the 2,000 synthetic training examples, anomaly and supervised models, charts, and findings.
- Figures and tables in the notebook and report match measured baseline artifacts (100,000 transactions, 500 confirmed fraud, 2,000 augmentation rows, validation-selected queue model, 109 alerts).
- Short investigation and model evaluation report is present and distinguishes scores from dispositions.
- Portfolio screenshots exist and contain no customer names, emails, phones, or note text.
- Automated tests still pass; no Phase work beyond portfolio publication is started.

## Phase 6 results

Portfolio publication is complete.

Deliverables:

- `notebooks/sentinel_coursera_portfolio.ipynb` (executed, 14 cells, measured outputs)
- `docs/investigation_model_evaluation_report.md`
- `docs/screenshots/*.png` (aggregate KPI and chart images, no PII)
- `scripts/build_phase6_portfolio.py`

```text
python scripts/build_phase6_portfolio.py
{"notebook": "...\\notebooks\\sentinel_coursera_portfolio.ipynb", "cells": 14, "screenshots": [7 files]}
```

```text
ruff check src tests dashboard
All checks passed!
```

```text
pytest -q
36 passed, 2 warnings in 10.83s
```

The warnings remain the Python 3.12 sqlite3 datetime adapter deprecation via SQLAlchemy.

### Acceptance status

| Criterion | Status |
|---|---|
| Executed Coursera notebook with required sections | Met |
| Measured EDA, augmentation, models, charts, findings | Met |
| Figures match baseline artifacts (100k / 500 / 2k / 109) | Met |
| Short investigation and model evaluation report | Met |
| Screenshots without names, emails, phones, or note text | Met |
| Existing suite remains green | Met |

### Limitations

- Notebook execution requires local baseline DB plus `reports/model` artifacts.
- Demo screenshots are aggregate chart/KPI renders, not live Streamlit window captures.
- Plotly interactive views remain in the notebook; PNG demos use matplotlib.

### Outstanding

None for the specified development phases. Do not push or publish unless asked.

### Recommended commit message

```text
Publish the Coursera notebook, evaluation report, and demo screenshots.

Load measured Phase 1–5 artifacts so the portfolio materials do not invent metrics or expose synthetic PII.
```

## Ethics and bias hardening (post-Phase 6)

Reviewed code efficiency/readability, ethics, and proxy bias against the specification and Cursor rules.

### Findings acted on

1. **High — geography proxy in model inputs.** On the seed-42 baseline book, `geographic_inconsistency` fired on about 48% of confirmed-fraud rows and about 0.01% of legitimate rows. It remains available as investigator evidence and operational points, but it was removed from `MODEL_NUMERIC` / model pipelines. SHAP no longer attributes a geography model contribution.
2. **Medium — forbidden proxy surface.** Forbidden feature columns now include city, state, region, and raw location fields in addition to segment and contact fields.
3. **Medium — monitoring gap.** Added `sentinel.analysis.bias.audit_proxy_risk` to report mismatch rates by label and confirmed rates by region/segment without feeding those slices into models.
4. **Low — readability/efficiency.** Window counts in feature history use `bisect` on ascending timestamps. Dashboard investigation view labels segment/region as non-model context.

### Tests

```text
ruff check src tests dashboard
All checks passed!

pytest -q
40 passed, 2 warnings
```

### Follow-up

Regenerate baseline `reports/model/metrics.json` and the alert queue after this feature-set change before quoting model-card tables as current measured results.

## Phase 6A.1 — UI/UX audit (no implementation)

Developer approved Stage 6A.1 only on 2026-12-08: inspect the live Streamlit console, write `docs/ui_ux_audit.md`, and stop for approval before shell or investigation UX work.

Inspected `dashboard/app.py`, `src/sentinel/dashboard/`, `scripts/launch_sentinel_console.bat`, and every live page at `http://127.0.0.1:8501/` against the baseline book. Captured screenshots under `docs/screenshots/ui_audit/`. Did not change presentation code, navigation, queries, or the launcher.

Highest-priority findings: confirmed-fraud labels on the overview landing page; no click-through from alerts to the workspace; investigation header omits trigger amount and model rationale; untokenized CSS plus Streamlit Deploy chrome; snake_case tables. Extra briefing pages (Transactions, Customer intelligence, Risk assessment, Audit log, Reports, Settings) do not exist and must not be stubbed.

Next: wait for approval of the 6A.2–6A.5 plan in `docs/ui_ux_audit.md`.

## Stage 6A.1 follow-up — table layout and alert links

Developer asked to fix offset tables and make `alert_id` open an investigation, while keeping the Alert Queue picklist.

- Overview and queue tables sit in equal-height bordered cards; the 90-day daily count table moved under an expander so it no longer hangs beside the priority queue.
- Column labels, currency, and timestamps are formatted in `src/sentinel/dashboard/tables.py`.
- Alert ID cells are same-tab hyperlinks (`?open_alert=`) that open or resume the case and switch to the investigation workspace. The Alert id picklist remains.
- Tests: `pytest -q` → 44 passed.

## Stage 6A.2 — Application shell

Developer recapped stages 6A.1–6A.5 after the audit. Implemented the shell only: native Streamlit theme tokens, grouped five-page navigation, branding, and shared Plotly/format helpers. Did not add placeholder pages. Queue filters, workspace query, and moving confirmed-fraud off Overview remain 6A.3–6A.4.

- `.streamlit/config.toml`: dark tokens, Inter, compact padding, `client.toolbarMode = "minimal"`.
- `src/sentinel/dashboard/theme.py`: token map, asset paths, Plotly layout helper.
- Sidebar: `st.logo`, Financial crime intelligence caption, environment chip, investigator id.
- Navigation: Workspace (overview, alert queue, investigations) and Intelligence (fraud analytics, model performance) via `st.navigation`.
- Tests: `ruff check src tests dashboard` passed. `pytest -q` → 46 passed.

## Stage 6A.3 — Investigation experience

Developer approved Stage 6A.3 on 2026-12-08. Queue filters, selected-alert preview, workspace scores/reasons, note drafts, confirmed transitions, and human-readable audit landed. Did not add placeholder pages, a full-book explorer, or device/account-event panels. Confirmed-fraud series stay on Overview until 6A.4.

- Queue: status, channel, and evidence-point filters kept; priority, transaction type, date range, and Clear filters added with session-persistent keys. Alert ID links and the Alert id picklist remain. Selected-alert preview shows amount, scores, and reason sources.
- Workspace query: `load_case_workspace` now returns linked-alert `scores` and `reasons` without emails, phones, or `fraud_labels`.
- Workspace header: linked alert, amount, channel, time, evidence points, classifier/anomaly scores, and observable vs model reasons. Tabs are Evidence, History, Notes & disposition, and Audit.
- Notes use a per-case draft key. Apply transition opens a confirmation dialog. Audit summaries omit rationale and note text.
- Tests: `ruff check src tests dashboard` passed. `pytest -q` → 52 passed.

## Stage 6A.3 independent review — 2026-12-08

Independent review of Stage 6A.3 (investigation experience) against `docs/project_specification.md` §§11–12, 14, 17–18, persistent Cursor rules, and the 6A.3 acceptance list in `docs/ui_ux_audit.md` §10. Did not start Stage 6A.4.

Files inspected (this stage and its tests): `dashboard/app.py`, `src/sentinel/dashboard/queries.py`, `src/sentinel/dashboard/tables.py`, `src/sentinel/dashboard/__init__.py`, `src/sentinel/dashboard/actions.py`, `tests/unit/test_dashboard_filters.py`, `tests/unit/test_dashboard_tables.py`, `tests/integration/test_dashboard.py`, plus workflow and data-dictionary checks for scores/reasons.

### Findings corrected in this review

| Severity | Finding | Action |
|---|---|---|
| High | Persisted Alert id could remain selected after filters dropped it, so Open investigation could act on an alert that is not in the filtered open set. | `coerce_id_choice` clamps the picklist before render; the Open callback reads session state against the current open-id list. |
| High | Workspace score/reason tests did not bind rows to the opened alert; queue tests did not forbid `label_role` or contact columns. | Integration assertions now require scores/reasons for that `alert_id` only, and forbid `label_role` / email / phone / full_name on the queue frame. |

### Unresolved findings (not corrected; outside 6A.3 or below High)

| Severity | Finding |
|---|---|
| High | Stored `alert_reasons` still list `geographic_inconsistency` as `model_contribution`. Spec and ethics rules treat geography as observable evidence only. This is a stale queue artifact; regenerating the Phase 4 queue is a data step, not a 6A.3 presentation filter. |
| Medium | Overview still shows confirmed-fraud counts and a dual-axis confirmed series. Explicitly reserved for 6A.4. |
| Medium | Reason-code chart/table on the queue is book-wide, not constrained by the filtered frame. |
| Medium | Case `created_at` / `updated_at` are loaded but not shown in the workspace header (they remain on the case row and in audit). |
| Medium | No Streamlit AppTest coverage of widget interaction; persistence and confirm-dialog presence are source assertions plus live inspection. |
| Low | `dashboard/app.py` still owns a large amount of layout code; unused `customer_state` is selected in the workspace query. |
| Low | Device and account-event timelines remain absent (deferred by audit default). |

No Critical defects. Ledger money remains integer cents; dollar conversion is display-only. Workspace SQL does not join `fraud_labels` or select emails/phones. Lifecycle writes still go through `sentinel.investigations.workflow`. Blank rationale still fails. No SAR filing or account restriction.

### Acceptance criteria (6A.3)

| Criterion | Status |
|---|---|
| Keep status, channel, evidence-point filters; add priority, type, date, clear-all, stable keys | Met |
| Selected-alert preview (amount, scores, reasons); picklist and Alert ID open-and-navigate | Met |
| Workspace header: linked alert, amount, channel, time, scores, reasons | Met |
| Observable vs model vs notes vs (not shown) ground truth | Met |
| Notes draft key; confirm Apply transition | Met |
| Query loads linked-alert scores and reasons | Met |
| Filters constrain the frame; open case calls workflow; blank rationale fails; emails/phones absent | Met |
| No placeholder nav pages; no full-book explorer | Met |
| Confirmed-fraud off Overview | Not in 6A.3 (6A.4) |

### Tests (after High corrections)

```text
ruff check src tests dashboard
All checks passed!

pytest -q
55 passed, 2 warnings in 12.47s
```

Reproducibility: the dashboard path is deterministic SQL plus display helpers. The integration test still rebuilds the seeded test book (500 transactions, 24 confirmed, 16 suspected) and asserts those counts.

### Recommendation

**GO** for Stage 6A.4 after explicit developer approval. Do not start 6A.4 until that approval. Remaining High item is queue regeneration for geography-as-model-contribution, not a 6A.3 presentation defect.

Recommended commit message: `Harden 6A.3 queue selection and bind workspace scores to the opened alert`.

## Stage 6A.4 — Analytical experience — 2026-12-08

Approved by the developer (`Approve next steps`). Did not start Stage 6A.5. Did not regenerate the Phase 4 alert queue.

### Completed functionality

- Overview daily SQL no longer joins `fraud_labels`. `transaction_count` is `COUNT(*) FROM transactions` (corrected in the 6A.4 review; it previously summed `fraud_labels`). The snapshot still returns measured `confirmed_fraud` / `suspected_activity` counts for tests, but the page shows operational KPIs only (transactions, open alerts, open investigations, alerted value) plus the queue model/stage/threshold.
- Overview chart is `daily_volume_figure` (transactions only). Caption states ground-truth labels are not shown.
- Fraud analytics is the ground-truth surface: labeled simulated `fraud_labels`, dual-axis `daily_confirmed_figure`, channel/typology charts with humanized labels, heatmap as book activity not fraud.
- Model performance: readable headers, `mark_queue_model` flags the selected row, bar colors emphasize the queue model, metrics still come only from `metrics.json`.
- Phase 6 notebook generator `_VIZ` now emits volume vs confirmed figures separately. `daily_activity_figure` remains a dispatcher for older notebook cells.

### Files

- `src/sentinel/dashboard/queries.py`
- `src/sentinel/dashboard/charts.py`
- `src/sentinel/dashboard/tables.py`
- `dashboard/app.py`
- `scripts/build_phase6_portfolio.py`
- `tests/integration/test_dashboard.py`
- `tests/unit/test_dashboard_tables.py`
- `tests/unit/test_dashboard_charts.py`
- `docs/ui_ux_audit.md`

### Acceptance criteria (6A.4)

| Criterion | Status |
|---|---|
| Overview without pre-investigation confirmed-fraud series | Met |
| Overview snapshot still returns measured counts | Met |
| Analytics labeled simulated ground truth; restyled charts | Met |
| Analytics still joins `fraud_labels` only on that page | Met |
| Model page: readable headers, selected-model emphasis, `metrics.json` only | Met |
| Model table still reads `metrics.json` | Met |

### Tests

```text
ruff check src tests dashboard
All checks passed!

pytest -q
58 passed, 2 warnings in 9.87s
```

Geography-as-model-contribution remains a stale Phase 4 queue artifact, not a 6A.4 presentation defect.

Recommended commit message: `Keep confirmed-fraud series off Overview and label analytics as simulated ground truth`.

## Stage 6A.4 independent review — 2026-12-08

Independent review of Stage 6A.4 (analytical experience) against `docs/project_specification.md` §§12, 14–15, 17–18, persistent Cursor rules, and the 6A.4 acceptance list in `docs/ui_ux_audit.md` §10. Did not start Stage 6A.5.

Files inspected (this stage and its tests): `dashboard/app.py` (`_render_overview`, `_render_analytics`, `_render_model`), `src/sentinel/dashboard/queries.py`, `src/sentinel/dashboard/charts.py`, `src/sentinel/dashboard/tables.py` (`mark_queue_model`, `COLUMN_LABELS`, `humanize_token`), `scripts/build_phase6_portfolio.py` (`_VIZ`, screenshot KPIs), `tests/integration/test_dashboard.py`, `tests/unit/test_dashboard_charts.py`, `tests/unit/test_dashboard_tables.py`.

### Findings corrected in this review

| Severity | Finding | Action |
|---|---|---|
| High | Overview `transaction_count` was `sum(_label_counts())`, so the operational volume KPI was sourced from `fraud_labels` rather than the ledger. | Count `SELECT COUNT(*) FROM transactions`. Snapshot still returns measured label counts for tests. Source assertions now require overview SQL to omit `JOIN fraud_labels`, analytics to keep that join, and the model loader to read `metrics.json`. |

### Unresolved findings (not corrected; outside 6A.4 or below High)

| Severity | Finding |
|---|---|
| High | Stored `alert_reasons` still list `geographic_inconsistency` as `model_contribution`. Spec and ethics rules treat geography as observable evidence only. Stale Phase 4 queue artifact; regenerating the queue is a data step, not 6A.4 UI work. |
| Medium | `OverviewSnapshot` still carries `confirmed_fraud`, `suspected_activity`, and `confirmed_share_percent` for tests and the Phase 6 notebook EDA cell. The Overview page does not render them. |
| Medium | Alerted value still sums every alerted transaction, not open alerts only. Pre-existing Phase 5 query; 6A.4 did not change it. |
| Medium | Model comparison table includes `test_fraud_value_cents` as a raw integer. The fallback header says cents; it is not converted to display dollars. |
| Medium | `model_metric_figure` `_lookup` returns `0.0` when a model/stage row is missing, which can look like a measured zero. Pre-existing helper; 6A.4 only added selected-model colors. |
| Medium | Analytics companion tables still show snake_case channel/typology tokens and weekday integers `0`–`6`. Charts are humanized. Chart y-axis labels use `humanize_token` (`test f1`) rather than `COLUMN_LABELS`. |
| Medium | Channel bar `textposition="outside"` can still collide on crowded axes (audit 6A.1). |
| Medium | No Streamlit AppTest of widget interaction; 6A.4 locks behavior with query/source/unit tests plus live inspection. |
| Low | `daily_activity_figure` remains a dispatcher for older notebook cells. `charts.py` imports `humanize_token` from `tables.py`. `_pct` in `app.py` duplicates `_percent` in queries. |

No Critical defects. Ledger amounts stay integer cents; dollar conversion is display-only. Overview daily SQL does not join `fraud_labels`. Analytics is the labeled ground-truth surface and states that explicitly. Model figures are copied from `metrics.json`; no metrics were invented. No emails, phones, or names on these pages. No SAR filing or account restriction.

### Acceptance criteria (6A.4)

| Criterion | Status |
|---|---|
| Overview without pre-investigation confirmed-fraud series | Met |
| Overview snapshot still returns measured counts | Met |
| Analytics labeled simulated ground truth; restyled charts | Met |
| Analytics still joins `fraud_labels` only on that page | Met |
| Model page: readable headers, selected-model emphasis, `metrics.json` only | Met |
| Model table still reads `metrics.json` | Met |
| Overview volume counted from transactions, not labels | Met (corrected in review) |

### Tests (after High correction)

```text
ruff check src tests dashboard
All checks passed!

pytest -q
58 passed, 2 warnings in 12.47s
```

Reproducibility: overview/analytics/model paths are deterministic SQL plus display helpers. The integration test still rebuilds the seeded test book (500 transactions, 24 confirmed, 16 suspected) and asserts those counts. Chart unit tests do not depend on the book.

### Recommendation

**GO** for Stage 6A.5 after explicit developer approval. Do not start 6A.5 until that approval. Remaining High item is queue regeneration for geography-as-model-contribution, not a 6A.4 presentation defect.

Recommended commit message: `Count overview volume from the ledger and keep confirmed-fraud series on analytics`.

## Stage 6A.4 independent review (second pass) — 2026-12-08

Second independent review of Stage 6A.4 after the ledger-count correction. Scope is the current analytical-experience implementation against `docs/project_specification.md` §§12, 14–15, 17–18, persistent Cursor rules, and `docs/ui_ux_audit.md` §10. Did not start Stage 6A.5. Did not regenerate the Phase 4 queue.

Files re-inspected: `dashboard/app.py` (`_render_overview`, `_render_analytics`, `_render_model`), `src/sentinel/dashboard/queries.py`, `src/sentinel/dashboard/charts.py`, `src/sentinel/dashboard/tables.py`, `scripts/build_phase6_portfolio.py`, `tests/integration/test_dashboard.py`, `tests/unit/test_dashboard_charts.py`, `tests/unit/test_dashboard_tables.py`.

### Findings corrected in this review

| Severity | Finding | Action |
|---|---|---|
| High | Overview UI source test was case-sensitive (`"confirmed share"`) and did not forbid `confirmed_share_percent` / `snapshot.confirmed*`, so a Confirmed-share KPI would have passed. | Assert identifiers and a case-insensitive `"confirmed share"` check on `_render_overview`. |
| High | `model_metric_figure` `_lookup` returned `0.0` when a model/stage row was missing, which fabricates a measured zero on the model page 6A.4 restyled. | Return `NaN` for missing/null cells; keep a real `0.0` from `metrics.json`. Unit tests cover both cases. |

The first-pass High (overview volume counted from `fraud_labels`) remains corrected: `COUNT(*) FROM transactions`.

### Unresolved findings (not corrected; outside 6A.4 or below High)

| Severity | Finding |
|---|---|
| High | Stored `alert_reasons` still list `geographic_inconsistency` as `model_contribution`. Stale Phase 4 queue artifact; not 6A.4 UI work. |
| Medium | `OverviewSnapshot` still carries unused label fields for tests and the Phase 6 notebook EDA cell. The Overview page does not render them. |
| Medium | Alerted value still sums every alerted transaction, not open alerts only. |
| Medium | Model comparison table shows `test_fraud_value_cents` as a raw integer. The fallback header says cents; it is not converted to display dollars. |
| Medium | Analytics companion tables still show snake_case tokens and weekday integers. Chart y-axis labels use `humanize_token` (`test f1`) rather than `COLUMN_LABELS`. |
| Medium | Channel bar `textposition="outside"` can still collide on crowded axes. |
| Medium | No Streamlit AppTest of widget interaction. |
| Low | `daily_activity_figure` dispatcher; `charts.py` imports `humanize_token` from `tables.py`; `_pct` duplicates `_percent`. |

No Critical defects. Ledger amounts stay integer cents. Overview daily SQL does not join `fraud_labels`. Analytics remains the labeled ground-truth surface. Model figures still come from `metrics.json`. No emails, phones, or names on these pages. No SAR filing or account restriction.

### Acceptance criteria (6A.4)

| Criterion | Status |
|---|---|
| Overview without pre-investigation confirmed-fraud series | Met |
| Overview snapshot still returns measured counts | Met |
| Analytics labeled simulated ground truth; restyled charts | Met |
| Analytics still joins `fraud_labels` only on that page | Met |
| Model page: readable headers, selected-model emphasis, `metrics.json` only | Met |
| Model table still reads `metrics.json` | Met |
| Overview volume counted from transactions, not labels | Met |
| Model charts do not invent a zero for a missing stage | Met (corrected in this pass) |

### Tests (after High corrections)

```text
ruff check src tests dashboard
All checks passed!

pytest -q
60 passed, 2 warnings in 9.83s
```

Reproducibility: overview/analytics/model paths are deterministic SQL plus display helpers. The integration test still rebuilds the seeded test book (500 transactions, 24 confirmed, 16 suspected). Chart unit tests do not depend on the book.

### Recommendation

**GO** for Stage 6A.5 after explicit developer approval. Do not start 6A.5 until that approval. Remaining High item is queue regeneration for geography-as-model-contribution, not a 6A.4 presentation defect.

Recommended commit message: `Stop fabricating missing model-chart zeros and lock Overview off ground-truth KPIs`.

## Stage 6A.5 — Validation and polish — 2026-12-08

Approved by the developer (`start 6A.5.`). There is no later 6A stage. Did not regenerate the Phase 4 queue. Did not publish, deploy, or push.

### Plan and acceptance

- Contrast re-check on theme tokens; primary buttons dark enough for white labels
- Keyboard: keep native labels, skip-to-content, and confirm dialogs; do not CSS-patch focus rings
- Empty states and error copy with titles; no machine paths in DashboardError text
- Readable table cells (tokens, weekdays, cents as display dollars)
- `docs/demo_walkthrough.md`
- After screenshots in `docs/screenshots/ui_audit/after/`
- `ruff check src tests dashboard` and `pytest -q`

### Completed functionality

- `primaryColor` is `#0369A1` so white button labels meet AA; chart/link accent stays `#38BDF8` on `#0B1120`.
- Contrast ratios for text, muted text, accent-as-text, surfaces, and white-on-primary are asserted in tests.
- Empty states: no alerts, no matching filters, no cases, no notes. Page-load and action errors use `st.error(..., title=)`.
- Missing book / metrics errors no longer include filesystem paths.
- Tables humanize snake_case tokens, map weekday 0–6 to Sun–Sat, and format `*_cents` as display dollars. Channel bar labels that collided were removed; counts remain in the companion table.
- Demo walkthrough covers the eight-step hiring-manager path without SAR filing, account restriction, or operational ground truth.
- After screenshots: overview, queue, investigation evidence, analytics, model performance. Notes/audit stills omitted so note text is not committed.

### Files

- `.streamlit/config.toml`
- `src/sentinel/dashboard/theme.py`
- `src/sentinel/dashboard/tables.py`
- `src/sentinel/dashboard/charts.py`
- `src/sentinel/dashboard/queries.py`
- `dashboard/app.py`
- `tests/unit/test_dashboard_theme.py`
- `tests/unit/test_dashboard_tables.py`
- `tests/unit/test_dashboard_charts.py`
- `tests/integration/test_dashboard.py`
- `docs/demo_walkthrough.md`
- `docs/screenshots/README.md`
- `docs/screenshots/ui_audit/after/`
- `docs/ui_ux_audit.md`

### Acceptance criteria (6A.5)

| Criterion | Status |
|---|---|
| Contrast re-check | Met (token tests; darker primary for buttons) |
| Keyboard pass | Met (native widgets, labeled controls, skip link; no focus-ring CSS patch) |
| Empty states and error copy | Met |
| Before/after screenshots | Met (after folder; notes/audit not recaptured) |
| `docs/demo_walkthrough.md` | Met |
| Regression ruff + pytest | Met |
| No publish/deploy/push | Met |

### Tests

```text
ruff check src tests dashboard
All checks passed!

pytest -q
61 passed, 2 warnings in 10.03s
```

Limitations: Streamlit default focus rings may still fall below non-text contrast (library gap). Geography remains a stale queue `model_contribution`. Alerted value still sums every alerted transaction. This is an educational simulation, not production banking software.

Recommended commit message: `Polish console contrast, empty states, and the hiring-manager demo path`.

## Stage 6A.5 independent review — 2026-12-08

Independent review of Stage 6A.5 (validation and polish) against `docs/project_specification.md` §§11–12, 14–15, 17–18, persistent Cursor rules, and the 6A.5 acceptance list in `docs/ui_ux_audit.md` §10. There is no later 6A stage. Did not start a seventh phase. Did not regenerate the Phase 4 queue.

Files inspected (this stage and its tests): `dashboard/app.py` (empty states, titled errors, skip-to-content kept as Streamlit chrome, `_inject_style`), `.streamlit/config.toml`, `src/sentinel/dashboard/theme.py` (`primary`, `on_primary`, `contrast_ratio`), `src/sentinel/dashboard/tables.py` (`TOKEN_COLUMNS`, weekday/cents formatting), `src/sentinel/dashboard/charts.py` (channel-bar labels, `_lookup` NaN, `COLUMN_LABELS` y-axis), `src/sentinel/dashboard/queries.py` (path-free `DashboardError` copy), `tests/unit/test_dashboard_theme.py`, `tests/unit/test_dashboard_tables.py`, `tests/unit/test_dashboard_charts.py`, `tests/integration/test_dashboard.py`, `docs/demo_walkthrough.md`, `docs/screenshots/README.md`, and live after stills in `docs/screenshots/ui_audit/after/`.

### Findings corrected in this review

None. No Critical or in-scope High defects. 6A.5 production behavior matches the acceptance list.

### Unresolved findings (not corrected; outside 6A.5 or below High)

| Severity | Finding |
|---|---|
| High | Stored `alert_reasons` still list `geographic_inconsistency` as `model_contribution`. Spec and ethics rules treat geography as observable evidence only. Visible on the workspace Evidence tab and in after screenshot `03-investigation-workspace.png`. Stale Phase 4 queue artifact; regenerating the queue is a data step, not 6A.5 UI work. |
| Medium | Queue filter option labels remain snake_case tokens (`ach_cre…`); tables are humanized. Streamlit metric values truncate queue model/stage (`logistic regressi…`) so the full token is not readable without hovering. |
| Medium | `test_alert_volume` is not in `COLUMN_LABELS`, so that chart y-axis still falls back to `humanize_token` (`test alert volume`). `test_f1` is labeled `Test F1`. |
| Medium | Source tests lock four empty-state titles and `docs/demo_walkthrough.md` existence, but not `title="No matching alerts"` and not a path-free `DashboardError` assertion. |
| Medium | `OverviewSnapshot` still carries unused label fields. Alerted value still sums every alerted transaction. |
| Medium | No Streamlit AppTest of widget interaction. Keyboard coverage is labeled native controls, confirm dialogs, and Streamlit skip-to-content; focus rings were not CSS-patched. |
| Low | After-screenshot README lists five files; `02b`, `03b`, and `04b` stills are also in `after/`. Selected-alert preview still prints raw `channel`. `critical` on `surface` is 3.89 (chart line, not body text). |

No Critical defects. White-on-`#0369A1` is 5.93 and meets AA; white-on-accent `#38BDF8` remains 2.14 and is not used for button labels. Token text pairs used for copy (text, muted, accent-as-link, white-on-primary) are ≥ 4.5 on background, surface, and sidebar. Ledger amounts stay integer cents; dollar conversion is display-only. Overview daily SQL does not join `fraud_labels`. Analytics remains the labeled ground-truth surface. Model figures still come from `metrics.json`. After stills omit notes/audit so note text is not committed. Demo walkthrough forbids SAR filing, account restriction, and operational ground truth. No emails, phones, or names on the after stills.

### Acceptance criteria (6A.5)

| Criterion | Status |
|---|---|
| Contrast re-check | Met (token tests; darker primary for buttons; live stills use `#0369A1`) |
| Keyboard pass | Met (native labeled controls, skip-to-content, confirm dialog; no focus-ring CSS patch) |
| Empty states and error copy | Met |
| Before/after screenshots | Met (after folder; notes/audit not recaptured) |
| `docs/demo_walkthrough.md` | Met (8-step path; no SAR / restriction / operational `fraud_labels`) |
| Regression ruff + pytest | Met |
| No publish/deploy/push | Met |

### Tests (this review; no production changes)

```text
ruff check src tests dashboard
All checks passed!

pytest -q
61 passed, 2 warnings in 9.90s
```

Reproducibility: contrast helpers are deterministic. Table/chart unit tests do not depend on the book. The integration test still rebuilds the seeded test book (500 transactions, 24 confirmed, 16 suspected).

### Recommendation

**GO** to close Stage 6A. There is no later 6A stage and no Phase 7. Remaining High item is queue regeneration for geography-as-model-contribution, not a 6A.5 presentation defect. Do not publish, deploy, or push unless asked.

Recommended commit message: `Polish console contrast, empty states, and the hiring-manager demo path`.

## Phase 6B — Independent validation — 2026-12-08

Developer supplied the 6B–6E master release plan and instructed: inspect, save the plan, create release management, begin 6B only, stop at the 6B gate. No remediation, no retrain, no deploy, no push.

Audit evidence: `docs/release_validation.md` and `reports/release_validation/`. Process files: `docs/release/`, `.cursor/rules/08-release-management.mdc`.

```text
ruff check src tests dashboard
All checks passed!

pytest -q --tb=no
61 passed, 2 warnings in 12.23s

python scripts/audit_phase6b.py
exit 0
```

Recommendation: **CONDITIONAL GO** for 6B.1. High: stored models still include `geographic_inconsistency`; public hosting lacks session isolation. No Critical findings.

Recommended commit message: `Add Phase 6B release audit and release-management tracker`.

## Phase 6B.1 — Remediation and regression — 2026-12-12

Developer moved to the next phase after the 6B gate. Scope is 6B.1 only. 6C was not started. Nothing was deployed.

### Plan

1. Turn the 6B findings into tasks. Fix the high artifact defect. Leave medium items and hosting blockers documented.
2. Regenerate the seed-42 baseline book, retrain, and rebuild the queue so stored pipelines match the source feature set.
3. Copy the new measured figures into the model card, workflow, evaluation report, and notebook findings.
4. Re-run lint and pytest. Recommend a release-candidate version and stop.

### Completed

- `python -m sentinel.data.generate --profile baseline --skip-csv` wrote 5,000 customers, 100,000 transactions, and 500 confirmed-fraud labels.
- `python -m sentinel.ml.train --profile baseline` completed. Each of the six saved pipelines has 21 inputs and none is `geographic_inconsistency`.
- `python -m sentinel.risk.queue --profile baseline` wrote 93 alerts, 0 cases. Selected model: random forest after augmentation, validation F1 0.94, threshold 0.4394141951365077.
- Geography reasons on that queue: 39 `observable_evidence`, 0 `model_contribution`.
- `test_shap_names_the_separating_feature_as_a_model_contribution` now locks an empty SHAP group for geography.
- Recommended candidate version: 0.2.0rc1. Package version in `pyproject.toml` remains 0.1.0 until the candidate is accepted.

### Deferred

- REL-006: `reports/**` stays gitignored. Measured summaries are in `docs/`.
- R-08 alerted-value KPI, R-09 AppTest gap, and the nbconvert 7.16.6 advisory were not changed.
- R-02 shared SQLite and R-03 missing committed artifacts remain high hosting blockers for 6C. They are accepted as out of 6B.1, and they still block a public demo.

### Acceptance (6B.1)

| Criterion | Status |
|---|---|
| No unresolved critical findings | Met (none found in 6B) |
| No unresolved high findings without explicit risk acceptance | Met. R-01 mitigated. R-02 and R-03 explicitly left for 6C and block hosting |
| Core investigation workflow re-verified | Met by the existing lifecycle tests plus a fresh queue with 0 cases |
| Dataset integrity and model metrics re-checked | Met. Counts match the design targets. Card figures were copied from this run |
| Security findings rechecked | Met. No secrets added. Geography is evidence-only in the new artifacts. Hosting isolation is still open |
| Release candidate version recommended | Met. 0.2.0rc1 |

### Tests

```text
ruff check src tests dashboard
All checks passed!

pytest -q
61 passed, 2 warnings in 12.92s
```

The portfolio notebook was executed again and the aggregate screenshots were rewritten from this book. The daily chart reads confirmed fraud from the analytics query, because overview daily activity no longer carries that series.

### Recommendation

**GO** to begin Phase 6C planning when the developer approves it. Do not provision, deploy, or publish.

Recommended commit message: `Retrain the baseline queue without geography in the model`.

## Phase 6C — Deployment preparation — 2026-12-12

Developer approved Phase 6C. Nothing was provisioned or deployed. `main` was not pushed.

### Plan

Prepare a public demonstration without hosting it: recommend a host from current official limits, keep the Windows launcher, add a portable start path, require a prebuilt snapshot, give each browser a private database copy, and record a clean-environment test.

### Completed

- Hosting recommendation is one Render web service at 1 CPU / 2 GB plus a 1 GB persistent disk, when deployment is authorized. Community Cloud stays $0 but deploys from Git and would boot without the gitignored book. Costs and limits are cited in `docs/release/hosting_assessment.md` from the vendor pages read on this date.
- `python -m sentinel.launch` and `scripts/launch_sentinel_console.sh` start the console and do not train. `scripts/launch_sentinel_console.bat` still starts the local console.
- `SENTINEL_DEMO=1` copies the baseline book once per browser session. A write in that copy left the shared book at 0 cases. Reset demonstration replaces the copy. Model reports stay read-only.
- Open investigation now switches with the registered page object. A string path had raised `StreamlitPageNotFoundError` because the workspace page is a callable.
- CI installs `requirements.txt` and the editable package, then lints and tests. It does not deploy.

### Tests

```text
ruff check src tests dashboard
All checks passed!

pytest -q
67 passed, 2 warnings in 13.03s
```

A fresh virtual environment outside the repository installed the same pins and also reported 67 passed. `python -m sentinel.launch --check` found the prebuilt snapshot and did not train.

Local demonstration console: banner present, 100,000 transactions, 93 open alerts, random forest, threshold 0.4394. Geography was observable evidence only. Opening a case from the queue landed on the workspace. The shared book still had 0 cases.

### Acceptance (6C)

| Criterion | Status |
|---|---|
| Hosting recommendation with cost, limits, and official-docs citations | Met |
| Portable startup, Windows launcher preserved | Met |
| Public demo data strategy that does not retrain on every start | Met |
| Session isolation design documented | Met, and implemented behind `SENTINEL_DEMO` |
| Clean-environment test recorded | Met. Not a public URL |
| Explicit authorization before push, provision, or deploy | Met. This phase did not provision or deploy |

### Still blocked

- No authorization to provision or deploy. Phase 6C.1 has not started.
- The book and model reports remain gitignored, so a clone cannot serve the demo until the snapshot is copied onto a persistent disk.
- Session isolation has not been tested from a public URL.
- The nbconvert advisory, alerted-value KPI, and Streamlit AppTest gap stay deferred.

### Recommendation

**GO** to Phase 6C.1 only after an explicit authorization to provision and deploy. Do not deploy from this phase.

Recommended commit message: `Prepare a private demonstration session without deploying`.

## Phase 6C.1 — Live acceptance — 2026-12-12

Developer said to start the next phase. Render was not provisioned: this machine has no Render account, and the recommended host is a paid 1 CPU / 2 GB service plus a persistent disk. The check used a Cloudflare quick tunnel in front of the already running demonstration process (`SENTINEL_DEMO=1`, port 8502). The address was `https://monica-wireless-alternate-colored.trycloudflare.com`. It is HTTPS and asked for no developer login. It lives only while that tunnel process is running. It is not the Render deployment, and it was not announced.

No application code changed in this phase. The shared book was not committed.

### What the hosted pages showed

A fresh browser, after the page finished loading:

| Metric | Shown |
|---|---|
| Transactions monitored | 100,000 |
| Open alerts | 93 |
| Open investigations | 0 |
| Alerted value | $32,175.00 |
| Queue model | random forest |
| Queue stage | after augmentation |
| Validation threshold | 0.4394 |

Opening the first queue row created case SCB-000001 from alert 74. The workspace showed status NEW, priority high, customer 103, account `****0135`, amount $192.00, channel wire. That same session then showed 92 open alerts and 1 open investigation. Alerted value stayed $32,175.00, which is the deferred R-08 behavior (the KPI sums every alerted transaction, not the open queue only). No code change was made for it.

Model performance on the host showed random forest, after augmentation, threshold 0.4394, validation F1 0.9400.

Geography on the hosted queue was one reason-code row: geographic inconsistency, observable evidence, 39 alerts. There was no geographic inconsistency row under model contribution. On the opened case the observable line included geographic inconsistency. The model-contribution line did not.

The hosted text had no email address and no phone number. The page did not ask for a password.

### Session isolation

A second browser, opened after the case existed in the first, showed 100,000 transactions, 93 open alerts, and 0 open investigations. Its investigation workspace said "No cases yet." It did not show case SCB-000001.

After those visits, `data/processed/sentinel.db` still had 0 cases and 93 open alerts. The cases were only in private copies under the process temp directory.

### Reload

One reload of the browser that had opened the case came back over HTTPS and showed the release metrics again: 100,000 transactions, 93 open alerts, 0 investigations. The case did not survive. The demonstration session id is stored in Streamlit session state, and a full reload starts a new private copy. That is not a cross-visitor leak. It does mean a visitor loses the case on refresh. No load test was run.

### Acceptance (6C.1)

| Criterion | Result |
|---|---|
| Public URL loads over HTTPS without developer login | Met on the temporary tunnel. Durable host not provisioned |
| Core investigation workflow works on the host | Met. Case SCB-000001 opened from alert 74 |
| Displayed metrics match the approved local release | Met on a fresh session |
| Session isolation | Tested. Second browser and the shared book stayed at 0 cases |
| No sensitive information exposed | No email or phone. Account masked. Customer id is the synthetic integer |
| Screenshots from the hosted app | `docs/screenshots/live_acceptance/` |

### Recommendation

**CONDITIONAL.** The live checks passed on a temporary HTTPS URL. Do not treat that URL as the public release. Do not start Phase 6D, do not post, and do not push `main`. A durable host is still the Render service recorded in `docs/release/hosting_assessment.md`, with the prebuilt snapshot on a persistent disk. A full reload still starts a new private copy.

The 6C.1 tracker rows stay short of VERIFIED. Only VERIFIED counts, and a tunnel that dies with this machine is not a verified public deployment.

Recommended commit message: `Record live acceptance on a temporary HTTPS URL`.

## Local testing host — 2026-12-12

Developer asked to host the console on this machine for testing only. No Render service, no push to `main`, and no Phase 6D.

`python -m sentinel.launch --local` and `scripts/launch_sentinel_local.sh` bind Streamlit to `127.0.0.1:8502`, set `SENTINEL_DEMO=1`, and do not train. The ordinary launcher is unchanged and still uses the shared book unless `SENTINEL_DEMO` is set. The Windows `.bat` behavior is unchanged.

Recommended commit message: `Bind local testing to loopback with a private book copy`.

## Independent review — local testing host and Phase 6C.1 — 2026-12-12

Reviewed the current phase against `docs/project_specification.md`, the release acceptance criteria, and the persistent Cursor rules. Scope is the work since Phase 6C: the 6C.1 acceptance record and the local test launcher (`python -m sentinel.launch --local`). No later phase was started.

### Files inspected

`src/sentinel/launch.py`, `src/sentinel/demo.py`, `scripts/launch_sentinel_local.sh`, `scripts/launch_sentinel_console.bat`, `scripts/launch_sentinel_console.sh`, `dashboard/app.py` (session and money display paths), `src/sentinel/dashboard/queries.py`, `src/sentinel/dashboard/tables.py`, `tests/unit/test_demo_session.py`, the release tracker, acceptance criteria, decision log, and the hosted screenshots under `docs/screenshots/live_acceptance/`.

### Checks executed

```text
ruff check src tests dashboard
All checks passed!

pytest -q
69 passed, 2 warnings in 13.35s

python -m sentinel.launch --check
Prebuilt snapshot is present. No training was started.
```

The two warnings are the existing SQLAlchemy datetime-adapter deprecation. Shared book `data/processed/sentinel.db`, measured this review:

| Check | Result |
|---|---|
| Transactions | 100,000 |
| `fraud_labels` | 99,500 legitimate, 500 confirmed fraud |
| Label columns on `transactions` | 0 |
| Declined rows that change the balance | 0 |
| Posted rows whose cent movement disagrees with direction | 0 |
| Cases | 0 |
| Open alerts | 93 |
| Sum of alerted `amount_cents` | 3,217,500 ($32,175.00). The open-alert sum is the same because every alert is still open |
| `geographic_inconsistency` | 39 observable-evidence rows, 0 model-contribution rows |
| `queue.json` | seed 42, random forest, after augmentation, threshold 0.4394141951365077, validation F1 0.94, 93 alerts, 20,000 test rows |
| Customer emails | 5,000, all `@sentinel-community.test` |
| Customer phones outside `555-010` | 0 |

After the correction below, the loopback console was restarted. It listens on `127.0.0.1:8502` only, `SENTINEL_DEMO=1`, and the page shows Demonstration mode. The shared book still has 0 cases.

### Findings

| Severity | Finding | Status |
|---|---|---|
| Critical | None | — |
| High | Demonstration copies under the temp directory were mode 0755/0644. The copy contains the synthetic emails and phones the console does not display. Any other local user could read them. | Corrected. The session directory, its parent, and the database file are owner-only (0700/0600). Existing copies were restricted. Test `test_private_copy_is_not_readable_by_other_users` |
| High | An older console was still listening on port 8501 on all IPv6 addresses, without demonstration mode, so it could write the shared book. | Stopped during this review. It is not a code path of `--local` |
| Medium | A full browser reload starts a new private copy, so an open case does not survive refresh. The session id lives in Streamlit session state | Open. Not a cross-visitor leak |
| Medium | Alerted value sums every alert, not the open queue (R-08). Deferred at the 6B.1 gate. On this book both sums are $32,175.00 | Open, accepted earlier |
| Medium | Phase 6C.1 has no durable public HTTPS host. The tunnel used for the earlier check is stopped. Tracker rows are not VERIFIED | Open |
| Medium | The prebuilt book and model reports stay gitignored (R-03). A clone cannot serve the demo | Open |
| Medium | `streamlit run` and the Windows double-click launcher still use Streamlit's default address and the shared book. `--local` is opt-in. The `.bat` behavior was left unchanged on purpose | Open |
| Low | Display conversion `dollars_from_cents` uses a binary float. Posting and the alert sum stay integer cents, and the cent reconciliation above is 0 mismatches | Open. Not a ledger defect |
| Low | `--local` always uses port 8502 and does not open a browser. The URL is printed | Open |
| Low | No Streamlit AppTest (R-09) and the nbconvert advisory remain deferred from 6B.1 | Open |

No placeholder feature is presented as complete. The local launcher does what it says: loopback, private copy, no training. Geography remains investigator evidence, not a model contribution. Money in the book is integer cents.

### Acceptance

| Criterion | Status |
|---|---|
| 6C hosting recommendation, portable startup, no train-on-boot, session design, clean-environment test, no unauthorized deploy | Met in Phase 6C. This review did not reopen those tasks |
| 6C.1 public HTTPS URL without developer login | Not met as a durable host. The earlier tunnel is stopped |
| 6C.1 investigation workflow on a host | Met on that tunnel (case SCB-000001 from alert 74). Not a durable deployment |
| 6C.1 displayed metrics match the approved release | Met. Re-checked from `queue.json` and the shared book this review |
| 6C.1 session isolation | Tested on the tunnel. Copies are now owner-only. Reload still starts a new copy |
| 6C.1 no sensitive information exposed | Page text met this. The world-readable copy did not; that is corrected |
| 6D and later | Not started |

### Recommendation

**NO-GO** for Phase 6D. The local test console is fit for testing on this machine at `http://127.0.0.1:8502`. Phase 6C.1 is not a verified public deployment, and the release rule counts only VERIFIED tasks. Do not start 6D, do not post, and do not push `main` until that gate is explicitly approved.

Recommended commit message: `Keep demonstration copies readable only by the owner`.

## Phase 6D — GitHub portfolio draft — 2026-12-12

Developer said to start the next phase after the NO-GO. That approval covers a draft portfolio package only. The repository was not renamed, the live GitHub description was not changed, no GitHub Release was created, nothing was posted, and Phase 6D.1 was not started. Phase 6C.1 stays unverified.

### What this phase produced

- `docs/portfolio/repository_identity.md`. Proposed name `sentinel-financial-crime-intelligence`. `gh api repos/Jdiepeveencodes/sentinel-financial-crime-intelligence` returned HTTP 404. A name search returned `total_count` 0. The current repository remains private `AML-Tool-` with the existing description.
- `docs/portfolio/case_studies.md`. Alerts 74, 28, and 19 from the baseline queue: wire $192.00 (19,200 cents, 80 evidence points), card-not-present $720.00 (72,000 cents, 50 points), mobile deposit $7,600.00 (760,000 cents, 20 points). No names, emails, phones, or per-alert ground truth.
- `docs/portfolio/demo_script.md`. Local loopback path and the measured overview figures.
- `docs/portfolio/media_package.md`. Index of stills already in the repository. No new screenshots.
- README branding and links. Architecture section for the console and demonstration copies. Model card re-read against `metrics.json`: validation F1 0.94, threshold 0.4394141951365077, test alert volume 93, test F1 0.911917, confusion 88 / 5 / 12 / 19,895, true-positive value 3,048,100 cents. Draft release text in `docs/release/release_notes.md`.

Hygiene: no tracked database, model binary, or private-key material.

### Tests

```text
ruff check src tests dashboard
All checks passed!

pytest -q
70 passed, 2 warnings in 13.28s
```

The two warnings are the existing SQLAlchemy datetime-adapter deprecation. The portfolio test checks the measured figures and rejects email addresses in the case studies and demo script.

### Acceptance

| Criterion | Status |
|---|---|
| Name checked, repository not renamed | Met |
| Description drafted, live description unchanged | Met |
| README uses measured figures and states the limitation | Met |
| Architecture, model card, case studies, demo script, media index | Met |
| Case studies omit contacts and per-alert labels | Met |
| Draft release written, no GitHub Release created | Met |

### Recommendation

**GO** to Phase 6D.1 only after explicit approval. Do not post. Do not publish. Do not treat 6C.1 as a verified public deployment.

Recommended commit message: `Draft the portfolio package without publishing`.

## Phase 6D.1 — Launch package drafts — 2026-12-12

Developer said to start the next phase. That approval covers drafts only. Nothing was posted to LinkedIn, no site was published, the repository was not renamed, and Phase 6E was not started.

### What this phase produced

- `docs/portfolio/fact_sheet.md`. Seed 42, 100,000 transactions, 500 confirmed fraud, random forest after augmentation, validation F1 0.94, threshold 0.4394141951365077, 93 test alerts, test F1 0.911917, confusion 88 / 5 / 12 / 19,895. States that this is not a production AML system.
- `docs/portfolio/linkedin_announcements.md`. Three drafts. Each file says do not post. No public URL.
- `docs/portfolio/linkedin_featured.md`. Featured fields. URL left blank.
- `docs/portfolio/resume_entries.md`. Project bullets only. No employer or job title added.
- `docs/portfolio/website_content.md`. Page copy for a later site. Local demo only.
- `docs/portfolio/interview_guide.md`. Talking points tied to the measured queue, including geography, cents, the threshold fold, and alerted value.
- `docs/portfolio/launch_package.md`. Index of the drafts.

### Tests

```text
ruff check src tests dashboard
All checks passed!

pytest -q
71 passed, 2 warnings in 13.10s
```

The two warnings are the existing SQLAlchemy datetime-adapter deprecation.

### Acceptance

| Criterion | Status |
|---|---|
| Fact sheet uses measured figures and states the limitation | Met |
| Announcements, Featured copy, resume bullets, website copy, interview guide | Met, as drafts |
| No public demo URL, customer email, or phone number | Met |
| Nothing posted. Featured URL blank | Met |
| Resume does not invent an employer | Met |

### Recommendation

**GO** to Phase 6E only after explicit approval. Do not submit the Coursera notebook. Do not post the LinkedIn drafts.

Recommended commit message: `Draft the launch package without posting`.

## LinkedIn package canceled; Phase 6E notebook — 2026-12-12

Developer canceled the LinkedIn launch package and asked for a test gate. If the gate passed, start the next phase. Phase 6E is that next phase. The Coursera notebook was not submitted.

### Test gate

```text
ruff check src tests dashboard
All checks passed!

pytest -q
71 passed, 2 warnings in 12.82s

python -m sentinel.launch --check
Prebuilt snapshot is present. No training was started.
```

The two warnings are the existing SQLAlchemy datetime-adapter deprecation. That gate is a **GO** for Phase 6E. It does not make Phase 6C.1 a verified public deployment, and it does not revive the LinkedIn drafts.

### Cancellation

Phase 6D.1 tasks are CANCELED. They are not VERIFIED. `docs/portfolio/launch_package.md` says the package is canceled. The draft files remain so the cancellation is visible. They were not posted.

### Phase 6E

`notebooks/coursera_fraud_detection_workflow.ipynb` is derived from the portfolio notebook and the application. It loads measured artifacts and does not train. `nbclient` re-executed all 6 code cells from the repository root. Output: profile baseline, seed 42, database `sentinel.db`, 2,000 augmentation rows, random forest after augmentation, threshold 0.4394141951365077, 93 alerts, 0 cases.

The assignment check and the do-not-submit instruction are in `docs/portfolio/coursera_submission.md`. The short findings report remains `docs/investigation_model_evaluation_report.md`. Of the 2,000 augmentation rows, 1,750 are confirmed and 250 suspected rows stay out of the binary matrix.

After the notebook test was added:

```text
pytest -q
72 passed, 2 warnings in 12.77s
```

### Recommendation

Stop. Do not submit the notebook. Do not post the canceled LinkedIn drafts. The final release report has not been started.

Recommended commit message: `Cancel the LinkedIn package and execute the Coursera notebook`.

## Synthetic data lab

The lab is a new entry point around the existing generator. It does not replace the seed-42 baseline and it does not change training. Exact class and typology counts use the existing largest-remainder allocator. A validated dataset id is immutable. Unsupported channel, missingness, drift, and unusual-legitimate overrides are rejected instead of being ignored. Additional training rows are recorded as excluded from the baseline count.

```text
ruff check src tests dashboard
All checks passed!

pytest -q
81 passed, 2 warnings in 14.81s
```

The two warnings are the existing SQLAlchemy datetime-adapter deprecation. Nine of the tests are new lab checks. The previous 72 tests still pass.

## Synthetic data laboratory dashboard

The Research & Development group adds Synthetic Data Laboratory and Dataset Registry. Training Experiments is not linked because that page does not exist. Sliders update a projected allocation from the existing deterministic allocator. Generate is a separate button. A demonstration session can generate at most 2,000 transactions and 500 customers. Output stays in session research storage. The operations book, investigations, and trained models are not replaced, and the laboratory does not retrain a model.

Unusual legitimate prevalence, missing optional data, and drift severity are visible. A non-zero missing or drift value blocks generation because this generator does not apply those controls. Unusual legitimate activity stays with the overlap patterns, so the preview does not invent a count for it. Cancel during a running generation is not available. A laboratory dataset is not activated on the operations console.

```text
ruff check src tests dashboard
All checks passed!

pytest -q
94 passed, 2 warnings in 15.73s
```

The same two SQLAlchemy warnings remain. Thirteen of the tests are new laboratory checks. The previous 81 tests still pass.

A local demonstration session at `127.0.0.1:8502` generated a 2,000-transaction book in 0.977 seconds. Measured counts were 1,970 legitimate, 10 confirmed fraud, and 20 suspicious-only, with zero primary-key, foreign-key, duplicate, and balance errors. The operations book stayed `sentinel.db`.

## Training experiments

Training Experiments is now a Research & Development page. It trains only after Validate configuration and Start training. Moving a slider does not fit a model. A completed experiment is stored under the laboratory session. It is not copied to `reports/model`. The published metrics file was last written at 8:42 AM Pacific and was not updated by these runs.

Only a validated baseline book can be selected. Locked, stress, drift, demonstration, and augmentation-purpose datasets stay out of training. The stratified split remains the Coursera design: 80% development and 20% test, with validation equal to 25% of development. Chronological and customer-group splits are separate and are not forced to the same fraud rate. Suspicious-only rows are excluded from the binary matrix. A target prevalence below the current training share is rejected. Records are not removed and labels are not changed. Resampling is not available. Additional confirmed rows, when requested, are a prefix of the verified 1,750-row training-only pool. Incidents are not copied past that pool.

For 1,000 eligible training rows and 5 confirmed fraud rows, a 2% target requires 16 additional confirmed rows. The resulting share is 21/1,016, which rounds to 0.020669.

There is no generative investigation assistant. Governance for leakage, approval, rollback, and unsupported uses is in `docs/synthetic_data_lab/experiment_governance.md`. Approval and rollback change the experiment registry only.

```text
ruff check src tests dashboard
All checks passed!

pytest -q
109 passed, 2 warnings in 16.18s
```

The same two SQLAlchemy datetime-adapter warnings remain. Fifteen of the tests are new. The previous 94 tests still pass.

The automated logistic regression run used the 500-transaction test profile, seed 42, no added rows, class weight none, and the stratified split. Final test scoring was authorized once. It is not the published 100,000-transaction baseline and it is not a recommended operating point.

- Binary rows 484. Suspicious-only rows excluded: 16.
- Training rows 290. Training prevalence 0.048276.
- Validation rows 97, with 5 confirmed fraud. Prevalence 0.051546.
- Accuracy 0.989691. Precision 1.0. Recall 0.8. F1 0.888889.
- ROC-AUC 0.995652. Average precision 0.942857.
- False positive rate 0. False negative rate 0.2. Alerts 4. Alerts per 1,000 transactions 41.237113.
- Confusion matrix: 92 true negatives, 0 false positives, 1 false negative, 4 true positives.
- Confirmed transaction value identified 99,000 cents. Missed 6,000 cents. Flagged value 99,000 cents.
- Threshold 0.14046594029331383, selected on validation. Training 0.103 seconds. Artifact 5,681 bytes.
- Authorized test: 97 rows, prevalence 0.051546, precision 0.428571, recall 0.6, F1 0.5. Confusion matrix: 88 true negatives, 4 false positives, 2 false negatives, 3 true positives.

A local demonstration at `127.0.0.1:8502`, about 4:10 PM Pacific, generated the same 2,000-transaction baseline used by the laboratory (`ade1889ab39b29dbd102aef7d87870ef`) and trained logistic regression with no added rows. Experiment `6ee7bfab55f40053` completed in 0.17 seconds. The validation fold has only 2 confirmed rows, so the rates are unstable. The authorized test result was scored once and is not a reason to keep tuning.

- Training rows 1,188, including 6 confirmed fraud. Prevalence 0.005051. Suspicious-only rows excluded: 20.
- Validation and test each have 396 rows and 2 confirmed fraud. Prevalence 0.005051.
- Validation: accuracy 0.909091, precision 0.027778, recall 0.5, F1 0.052632, ROC-AUC 0.541878, average precision 0.016938, false positive rate 0.088832, false negative rate 0.5, alerts 36, alerts per 1,000 transactions 90.909091.
- Validation confusion matrix: 359 true negatives, 35 false positives, 1 false negative, 1 true positive.
- Confirmed value identified 1,600 cents. Missed 4,000 cents. Flagged transaction value 5,021,822 cents. Flagged value is not a realized loss or a recovered amount.
- Threshold 0.005832780755938149, selected on validation.
- Authorized test: accuracy 0.931818, precision 0.037037, recall 0.5, F1 0.068965, ROC-AUC 0.964467, alerts 27, alerts per 1,000 transactions 68.181818.
- A 0.10% target was rejected because the training prevalence is already 0.005051. No rows were removed.

The generator still does not inject missing values, drift, or a custom channel mix. A stress or drift book can be scored with the frozen model and the frozen threshold. That score does not refit the model. Cancel is available before training starts. The fit itself is synchronous, so there is no mid-run cancel. Isolation Forest scores remain anomaly scores. Logistic regression and random forest scores remain uncalibrated classifier scores.

## Public repository

The developer asked to publish this git entry for a LinkedIn portfolio post. The repository visibility change is recorded after the push. The canceled Phase 6D.1 drafts stay canceled. The new post is not one of those drafts, and it was not sent to LinkedIn from this environment.

