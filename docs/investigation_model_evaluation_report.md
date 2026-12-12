# Investigation and model evaluation report

Educational summary for the fictional Sentinel Community Bank simulation. Figures are copied from the measured baseline artifacts (`docs/exploratory_analysis.md`, `docs/model_card.md`, `docs/investigation_workflow.md`, and the local `reports/model` files). This is not a production bank report and does not authorize customer action.

## Scope

The portfolio application generates a synthetic retail book, compares anomaly and supervised detectors, scores a held-out alert queue with explainable reason codes, and supports investigator-driven case management through a Streamlit console.

## Book measured in this report

| Measure | Value |
|---|---:|
| Transactions | 100,000 |
| Legitimate | 99,500 |
| Confirmed fraud | 500 |
| Suspected activity | 0 on the baseline profile |
| Confirmed share of binary population | 0.50% |
| Augmentation rows in `synthetic_training_records` | 2,000 |

Confirmed fraud and suspected activity remain separate label roles. Suspected mule or laundering labels are not treated as confirmed fraud.

## Detection evaluation

Four models were compared on point-in-time features: majority class, Isolation Forest, logistic regression, and random forest. Thresholds were chosen on validation F1. Augmentation was appended to training only. The same stratified and chronological test folds were used before and after augmentation.

Selected queue model from validation only:

| Field | Measured value |
|---|---|
| Model | Random forest |
| Stage | After augmentation |
| Validation F1 | 0.94 |
| Validation threshold | 0.4394141951365077 |
| Stratified test rows | 20,000 |
| Alerts written | 93 |

Classifier scores on those alerts are uncalibrated. Isolation Forest supplies a separate anomaly score. Observable evidence contributes integer operational points from 0 to 100. None of those scores is a disposition.

Representative stratified test F1 values are recorded in `docs/model_card.md`. On this simulator, supervised test F1 is high before augmentation. Isolation Forest improves with the extra training rows, and the stratified random forest improves slightly. Logistic regression does not. Those numbers describe the synthetic generator, not live bank difficulty.

## Investigation workload

| Measure | Value |
|---|---:|
| Open alerts after the baseline queue | 93 |
| Cases opened by the automatic queue | 0 |
| Dispositions created by the automatic queue | 0 |
| Account restrictions | None |
| SAR filings | None |

Reason codes attach as `observable_evidence` or `model_contribution`. Model contributions are SHAP group sums and are not investigator conclusions. Opening a case, adding notes, escalating, dispositioning, closing, and reopening require the workflow API or the operations console. A disposition requires one of the five allowed outcomes and a non-blank rationale.

## Operational reading

1. Class imbalance is extreme by design. Accuracy alone is not a useful operating metric.
2. Channel overlap exists, but wire concentrates several confirmed typologies, so channel share must be read with counts.
3. Alert volume at the validation-selected threshold is modest (93 / 20,000 test rows) because the simulator is separable and the threshold is high.
4. Human review remains mandatory before any disposition.

## Demonstration materials

- Executed notebook: `notebooks/sentinel_coursera_portfolio.ipynb`
- Aggregate screenshots: `docs/screenshots/`
- Operations console: `streamlit run dashboard/app.py`

Screenshots show aggregate charts and KPI cards only. They do not include customer names, emails, phone numbers, or note text.
