# Release validation (Phase 6B)

Independent audit, 2026-12-08. **CONDITIONAL GO** for 6B.1. Do not start 6C until approved.

Detailed artifacts: `reports/release_validation/` (gitignored except as local evidence). Committable companions live under `docs/release/`.

## Baseline

| Item | Value |
|---|---|
| Branch | `main` |
| Commit | `ae0aaca4ee3e6d28be40912df623697f266fc2b4` |
| Working tree | Dirty (this 6B documentation set) |
| Python | 3.12.10 |
| App version | 0.1.0 |
| 6A | Implemented; 6A.5 independent review GO |

## Dataset (evaluated `sentinel.db`)

SHA-256 `590365534aaddc5fbf3d9f57b227660cb80fe9c29a76823c142951ccfdf58aef` (42,708,992 bytes).

| Target | Actual | Match |
|---:|---:|---|
| 5,000 customers | 5,000 | yes |
| 100,000 transactions | 100,000 | yes |
| 500 confirmed fraud | 500 | yes |
| 0.5% prevalence | 0.50% | yes |
| 2,000 extra training rows | 2,000 (1,750 confirmed + 250 suspected) | yes |
| 90-day window | 2026-01-01 → 2026-03-31 | yes |
| Eight typologies | Seven confirmed typologies per spec | see findings L1 |

Integrity: PK/FK/balances/labels/emails/phones **passed**. Channels overlap legitimate and fraud. Baseline suspected-activity count is 0 (test profile holds that label).

## Models

Implemented: majority class, Isolation Forest, logistic regression, random forest; stratified and chronological; before/after augmentation.

Selected queue model: logistic regression **before augmentation**, validation F1 0.99, threshold 0.9308466056539767, 109 test alerts.

Independent re-score of that joblib on the seed-42 test fold matched stored F1 0.947368 and confusion TP99/FP10/FN1/TN19890.

**HIGH:** that joblib still lists `geographic_inconsistency` as an input. Current `MODEL_INPUT_COLUMNS` does not. Live `alert_reasons` has 50 geography `model_contribution` rows.

Operational (test fold, not savings): 5.45 alerts/1,000 rows; 99 confirmed caught; 1 missed; 10 false positives; flagged confirmed value 3,170,500 cents. Illustrative 8 min/alert × 109 = 872 minutes — **not measured staffing**.

## Tests

`ruff` clean. `pytest` 61 passed / 2 warnings. `pip_audit` failed on nbconvert 7.16.6 (notebook tooling).

## Investigation

Isolated DB copy: cases for alerts 42 (confirmed_fraud), 14 (false_positive), 44 (suspicious_activity_requiring_escalation). Notes and audit persisted. No SAR, no account restriction.

## Security / deploy blockers

No secrets in source. Synthetic contact fields. Shared SQLite is unsafe for a public multi-visitor demo. Windows launcher preserved; no portable host config yet.

## Corrective actions (6B.1, not started)

1. Retrain and rebuild the queue so geography is evidence-only in artifacts as well as source.
2. Decide gitignore exception for `reports/release_validation/`.
3. Optionally bump nbconvert; refresh generation CSVs after queue.
4. Do not host until session isolation is designed (6C).

## Phase 6B.1 remediation — 2026-12-12

The seed-42 baseline book was generated again, models were retrained, and the queue was rebuilt with the current feature set. `geographic_inconsistency` is not an input on any of the six saved pipelines (21 inputs each). `alert_reasons` has 39 geography rows, all `observable_evidence`, and 0 `model_contribution` rows.

Measured queue: random forest after augmentation, validation F1 0.94, threshold 0.4394141951365077, 93 alerts on 20,000 stratified test rows, 0 cases. Book counts remain 5,000 customers, 100,000 transactions, and 500 confirmed-fraud labels.

R-01 is mitigated. R-02 and R-03 stay open and block hosting. Medium items R-08, R-09, the nbconvert advisory, and the gitignore exception for `reports/release_validation/` stay deferred. Recommendation: **GO** to begin 6C planning when the developer approves. Do not provision, deploy, or publish.
