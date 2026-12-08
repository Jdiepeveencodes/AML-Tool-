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
