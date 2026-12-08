# Investigation workflow

## Status

Phase 4 scores the untouched stratified test fold and stores alerts. It does not open cases, set dispositions, restrict accounts, or file suspicious-activity reports. The baseline command was:

```text
python -m sentinel.risk.queue --profile baseline
alerts_generated {"alert_count": 109, "model_name": "logistic_regression", "model_stage": "before_augmentation", "profile": "baseline", "test_rows": 20000}
```

`reports/model/queue.json` is gitignored. The database is gitignored. After that command the baseline book had 109 open alerts, 0 cases, 0 notes, and 0 evidence rows.

## Model choice

The queue reads `reports/model/metrics.json` and chooses among logistic regression and random forest, before and after augmentation, using validation only. The rule is maximum validation F1, then higher precision, then fewer alerts, then the model fit before augmentation, then logistic regression. Test metrics are not read.

On the baseline book that choice is logistic regression before augmentation. Its stored validation F1 is 0.99. Its validation threshold is 0.9308466056539767. The test fold has 20,000 rows, and 109 of them meet the threshold. That is the same alert volume recorded for this model in `docs/model_card.md`.

## Three scores

Each alert has three rows in `alert_scores`:

| Kind | Baseline range on the 109 alerts | Meaning |
|---|---|---|
| `classifier_score` | 0.950301 to 1.0 | Uncalibrated logistic score. Not a confirmed-fraud probability. |
| `anomaly_score` | -0.163282 to 0.060126 | Isolation Forest score from the same stage. Higher means more anomalous. |
| `operational_risk_score` | 0 to 80 | Integer evidence points. Not a model probability. |

Evidence points use a fixed policy, not a fit on labels:

| Code | Points | Observable rule |
|---|---:|---|
| Unfamiliar device | 20 | `unfamiliar_device` is 1 |
| Geographic inconsistency | 15 | `geographic_inconsistency` is 1 (evidence only; not a model input) |
| Unfamiliar counterparty | 15 | `new_counterparty` is 1 |
| Recent profile change | 15 | `recent_profile_change` is 1 |
| Amount deviation | 15 | `amount_deviation` is 1 |
| Unusual frequency | 10 | `count_prior_1d` is at least 5 |
| Amount relative to balance | 10 | `amount_to_balance_bp` is at least 5,000 |

The total is capped at 100. Priority bands, applied when a person opens a case, are low below 30, medium from 30, and high from 60.

## Reason codes

SHAP contributions use the logistic model against the transformed origin: numeric features at their training means, and categories turned off. A positive group sum is stored as `model_contribution`. A flag or threshold that is actually true is stored as `observable_evidence`, with a null contribution. The same code can appear twice, once for each source. Geographic inconsistency has no SHAP group because it is excluded from model inputs; it can still appear as observable evidence.

Baseline counts on the 109 alerts:

| Code | Observable evidence | Model contribution |
|---|---:|---:|
| Unfamiliar device | 72 | 72 |
| Amount deviation | 63 | 81 |
| Unusual frequency | 0 | 74 |
| Unfamiliar counterparty | 49 | 49 |
| Geographic inconsistency | 50 | 50 |
| Recent profile change | 30 | 30 |
| Amount relative to balance | 0 | 33 |

Unusual frequency and amount relative to balance did not meet the fixed observable rules on these alerts. Their model-contribution counts come from SHAP on the related numeric features. Those rows are model contributions, not investigator conclusions.

Suspected-activity rows are not in the stratified test fold, so the queue does not alert them and does not mark them as confirmed fraud.

## Case lifecycle

`sentinel.investigations.workflow` supports:

NEW → TRIAGED → UNDER REVIEW → DISPOSITIONED → CLOSED

Escalation is available from triage, review, and a disposition. A closed or dispositioned case can be reopened. Reopening clears the current disposition and keeps the prior rationale in `audit_events`. Closing requires a disposition. A disposition requires one of the five outcomes and a non-blank rationale:

- confirmed fraud
- false positive
- suspicious activity requiring escalation
- additional evidence required
- no determination

Opening a case links the alert, copies the customer and account references, and attaches transactions on that account at or before the alert timestamp. Linking another open alert on the same account extends that history to the linked alert's timestamp and adds its reason codes; already-attached transactions are not duplicated. Observable reasons become risk-indicator evidence. SHAP reasons become model-contribution evidence. The account status is not changed. Notes are stored on the case. The application log records the note id and omits the note text.

The baseline queue does not call this workflow. The lifecycle is covered by `tests/integration/test_queue.py` on the test profile. The Phase 5 Streamlit console opens cases and applies transitions through `sentinel.dashboard.actions`, which wraps this module.
