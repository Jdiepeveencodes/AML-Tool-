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

## Outstanding

Phase 3 has not been approved. Do not start feature stores, model training, augmentation, alerts, or the dashboard until it is.

## Recommended commit message

```text
Describe the synthetic book before any model training.

Measure class imbalance, channels, typologies, and data quality from the generated ledger, and keep customer contact fields out of the summary.
```
