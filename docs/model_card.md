# Model card

## Status

Phase 3 training and the Phase 4 alert queue have been run on the baseline book (seed 42, scikit-learn 1.9.1, 100 trees). Training metrics below are copied from `reports/model/metrics.json` after `python -m sentinel.ml.train --profile baseline --n-estimators 100`. Queue figures are copied from `reports/model/queue.json` after `python -m sentinel.risk.queue --profile baseline`. Those files and the fitted pipelines under `reports/model/models/` are gitignored. This card is an educational record of a fictional book. It is not a production fraud system, and it does not authorize a customer decision.

Re-read on 2026-12-12 for Phase 6D, from the same files, without retraining: stratified random forest after augmentation, validation F1 0.94, threshold 0.4394141951365077, test alert volume 93, test F1 0.911917, confusion matrix 88 true positives, 5 false positives, 12 false negatives, 19,895 true negatives, confirmed-fraud value on true positives 3,048,100 cents. The tables below match that read.

## Intended use

Compare a majority-class baseline, Isolation Forest, logistic regression, and a random forest on point-in-time features from the fictional Sentinel book. The comparison shows how class imbalance, augmentation, and the choice of split change precision, recall, and alert volume. Scores support that comparison only.

## Score kinds

| Kind | What the run stored |
|---|---|
| Majority score | Constant zero. The validation rule sets the threshold to 1, so alert volume is 0. |
| Anomaly score | Negative `decision_function` from Isolation Forest. A higher value means more anomalous. Stored on each Phase 4 alert. |
| Classifier score | Uncalibrated `predict_proba` from logistic regression or the random forest. Stored on each Phase 4 alert. |
| Operational risk score | Integer evidence points from 0 to 100 on each Phase 4 alert. Fixed observable weights. Not a model probability. |

Classifier scores are uncalibrated. They are not confirmed-fraud probabilities. Thresholds were chosen on the validation fold by maximum F1. Ties prefer higher precision, then fewer alerts. The test fold was not used to choose them. The three alert score kinds stay distinct from investigator dispositions.

## Population and splits

The binary population is the baseline book: 99,500 legitimate rows and 500 confirmed-fraud rows. The baseline book has 0 suspected-activity rows, so none were excluded. Suspected activity stays out of `y` when it is present; the test profile checks that exclusion.

The stratified split is 60% train, 20% validation, and 20% test, stratified on confirmed fraud with seed 42:

| Fold | Rows | Legitimate | Confirmed fraud |
|---|---:|---:|---:|
| Train | 60,000 | 59,700 | 300 |
| Validation | 20,000 | 19,900 | 100 |
| Test | 20,000 | 19,900 | 100 |

The chronological split sorts by timestamp and then transaction id. The earliest 60% train, the next 20% validate, and the last 20% test. It is not stratified. The last 20,000 rows contain 112 confirmed-fraud rows. The middle 20,000 contain 107. The earliest 60,000 contain 281.

Augmentation is appended only to the training matrix, after both splits exist. Validation and test transaction ids are unchanged. The stored comparison flag checks that validation and test row counts and positive counts match before and after. Both splits keep 20,000 test rows.

## Augmentation

`synthetic_training_records` holds 2,000 rows from source `phase3_synthetic`, seed 42:

| Role | Count | Use |
|---|---:|---|
| Confirmed fraud | 1,750 | Appended to the training matrix only. Account-takeover 350, card-not-present 400, ATM 200, ACH 250, wire 150, elder exploitation 200, mobile deposit 200. |
| Suspected money mule | 250 | Stored with `is_confirmed_fraud = 0`. Excluded from the binary matrix. |

Augmented training size is 61,750 rows in both splits. Synthetic rows use their own account ids and do not rewrite baseline account histories, so validation and test features are the features computed on the baseline book.

## Features

Numeric inputs, kept in integer cents or basis points until scikit-learn scales them: amount, balance before the transaction, amount relative to that balance, prior posted-debit count, median, and mean, amount relative to that median, counts in the prior 1 and 7 days, prior same-channel count, account tenure in days, unfamiliar merchant, hour, day of week, unfamiliar device, amount deviation, recent profile change, and new counterparty.

Categorical inputs: channel, transaction type, and direction.

`StandardScaler` and `OneHotEncoder(handle_unknown="ignore")` sit inside each model pipeline and are fit on that model's training rows only. For logistic regression before augmentation, the scaled amount mean equals the training-column mean of `amount_cents` (the metrics file records both).

Excluded from model inputs: customer id, account id, name, email, phone, street, segment, city, state, region, postal code, raw location fields, label fields, disposition, and case id. Segment is omitted because the student and affluent labels can stand in for age and income. Raw geography is omitted. `geographic_inconsistency` is computed for investigators and operational evidence points but is **not** passed to Isolation Forest, logistic regression, or the random forest, because it concentrates on confirmed-fraud rows in this simulator. Elder exploitation is a phone-change and wire pattern. There is no age field. Labels are joined only to build `y`. They are not model inputs.

After changing the model input set, regenerate `reports/model/metrics.json` with `python -m sentinel.ml.train --profile baseline` before treating the tables below as current. The tables below are that regeneration, run on 2026-12-12 for Phase 6B.1. Each saved pipeline lists 21 inputs. None of them is `geographic_inconsistency`.

## Model settings

| Model | Settings used for this run |
|---|---|
| Majority class | Constant score 0. |
| Logistic regression | `class_weight="balanced"`, `max_iter=1000`, `random_state=42`. |
| Random forest | 100 trees, `max_depth=12`, `min_samples_leaf=5`, `class_weight="balanced_subsample"`, `n_jobs=1`, `random_state=42`. |
| Isolation Forest | 100 trees, contamination `min(0.5, max(training positive rate, 0.001))`, `n_jobs=1`, `random_state=42`. Fit on the feature matrix only. |

## Stratified test results

Untouched 20,000-row test fold. Positive count is 100, so precision at K uses K = 100. Fraud value is the sum of `amount_cents` on true positives.

### Before augmentation

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC | AP | FPR | Alerts | TP | FP | FN | TN | Fraud value (cents) | P@100 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Majority | 0.995000 | 0.000000 | 0.000000 | 0.000000 | undefined | 0.005000 | 0.000000 | 0 | 0 | 0 | 100 | 19900 | 0 | 0.000000 |
| Isolation Forest | 0.988700 | 0.191176 | 0.390000 | 0.256579 | 0.943295 | 0.207401 | 0.008291 | 204 | 39 | 165 | 61 | 19735 | 2,234,800 | 0.300000 |
| Logistic regression | 0.998300 | 0.830000 | 0.830000 | 0.830000 | 0.993669 | 0.870917 | 0.000854 | 100 | 83 | 17 | 17 | 19883 | 2,941,700 | 0.830000 |
| Random forest | 0.999100 | 0.945652 | 0.870000 | 0.906250 | 0.996670 | 0.933012 | 0.000251 | 92 | 87 | 5 | 13 | 19895 | 3,056,700 | 0.910000 |

Majority ROC-AUC is undefined because every score is the same. Its accuracy is 0.995 because 100 of 20,000 rows are confirmed fraud.

### After adding 1,750 confirmed rows to training

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC | AP | FPR | Alerts | TP | FP | FN | TN | Fraud value (cents) | P@100 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Majority | 0.995000 | 0.000000 | 0.000000 | 0.000000 | undefined | 0.005000 | 0.000000 | 0 | 0 | 0 | 100 | 19900 | 0 | 0.000000 |
| Isolation Forest | 0.993500 | 0.372881 | 0.440000 | 0.403670 | 0.954159 | 0.388002 | 0.003719 | 118 | 44 | 74 | 56 | 19826 | 2,363,200 | 0.420000 |
| Logistic regression | 0.997500 | 0.745098 | 0.760000 | 0.752475 | 0.988187 | 0.792816 | 0.001307 | 102 | 76 | 26 | 24 | 19874 | 2,852,100 | 0.760000 |
| Random forest | 0.999150 | 0.946237 | 0.880000 | 0.911917 | 0.996356 | 0.937354 | 0.000251 | 93 | 88 | 5 | 12 | 19895 | 3,048,100 | 0.920000 |

On this split, augmentation raised Isolation Forest test F1 from 0.256579 to 0.403670 and random-forest F1 from 0.906250 to 0.911917. It lowered logistic-regression F1 from 0.830000 to 0.752475.

## Chronological test results

Additional evaluation on the latest 20,000 transactions (112 confirmed). Precision at K uses K = 112. Thresholds still come from that split's validation fold.

### Before augmentation

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC | AP | FPR | Alerts | TP | FP | FN | TN | Fraud value (cents) | P@112 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Majority | 0.994400 | 0.000000 | 0.000000 | 0.000000 | undefined | 0.005600 | 0.000000 | 0 | 0 | 0 | 112 | 19888 | 0 | 0.000000 |
| Isolation Forest | 0.989750 | 0.248649 | 0.410714 | 0.309765 | 0.951147 | 0.266084 | 0.006989 | 185 | 46 | 139 | 66 | 19749 | 1,611,200 | 0.348214 |
| Logistic regression | 0.997450 | 0.740157 | 0.839286 | 0.786611 | 0.993859 | 0.841280 | 0.001659 | 127 | 94 | 33 | 18 | 19855 | 2,680,100 | 0.821429 |
| Random forest | 0.998800 | 0.879310 | 0.910714 | 0.894737 | 0.997035 | 0.927292 | 0.000704 | 116 | 102 | 14 | 10 | 19874 | 2,850,900 | 0.901786 |

### After adding 1,750 confirmed rows to training

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC | AP | FPR | Alerts | TP | FP | FN | TN | Fraud value (cents) | P@112 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Majority | 0.994400 | 0.000000 | 0.000000 | 0.000000 | undefined | 0.005600 | 0.000000 | 0 | 0 | 0 | 112 | 19888 | 0 | 0.000000 |
| Isolation Forest | 0.993350 | 0.411765 | 0.437500 | 0.424243 | 0.960888 | 0.482784 | 0.003520 | 119 | 49 | 70 | 63 | 19818 | 1,996,200 | 0.437500 |
| Logistic regression | 0.996900 | 0.701613 | 0.776786 | 0.737288 | 0.989875 | 0.796728 | 0.001860 | 124 | 87 | 37 | 25 | 19851 | 2,594,300 | 0.767857 |
| Random forest | 0.997800 | 0.746377 | 0.919643 | 0.824000 | 0.996167 | 0.920995 | 0.001760 | 138 | 103 | 35 | 9 | 19853 | 2,874,900 | 0.910714 |

On this split, augmentation raised Isolation Forest F1 from 0.309765 to 0.424243. Logistic-regression F1 fell from 0.786611 to 0.737288, and random-forest F1 fell from 0.894737 to 0.824000.

## Alert queue

The baseline queue uses the supervised model with the best stratified validation F1: random forest fit after augmentation. The validation F1 stored for that model is 0.94, and the validation threshold is 0.4394141951365077. On the 20,000-row stratified test fold this threshold flags 93 transactions, the same count as the test alert volume in the comparison above. Isolation Forest from the same stage supplies the anomaly score. Evidence points are a separate 0–100 scale. Details are in `docs/investigation_workflow.md`.

## Ethical considerations

See `docs/governance.md`. A false positive is a customer-harm outcome even in a simulation. Segment and raw geography stay out of the model. Home-state mismatch remains an observable reason for investigators and is audited with `sentinel.analysis.bias`; it is not a model feature. Human review is required before any disposition. The Phase 4 queue writes alerts and reason codes; it does not open cases, set dispositions, file a suspicious-activity report, or restrict an account.

## Limitations

- The data are synthetic. Opening balances are simplified so posting can be reconciled. These metrics do not measure a live bank.
- Confirmed fraud is 0.50% of the book by design. Majority accuracy of 0.995 on the stratified test is the class mix, not detection.
- Random-forest ROC-AUC of 0.996670 before augmentation means the simulator's typology rules are easy to separate from ordinary activity in this feature set. Both classes still share channels. The overlap is incomplete: Phase 2 measured a posted-debit median of 3,386 cents for legitimate rows and 19,200 cents for confirmed fraud.
- Each augmented account is posted with `post_ledger` from a 1,000,000-cent opening balance. Labeled rows see the balance after their own prior debits. History length, tenure, and clock time vary across examples.
- On the stratified split, augmentation improved Isolation Forest and, slightly, the random forest. It lowered logistic regression. On the chronological split it improved Isolation Forest and lowered both supervised models.
- Isolation Forest contamination follows the training positive rate. Its score is an anomaly ranking. On the stratified test, precision at the validation F1 threshold is 0.191176 before augmentation and 0.372881 after.
- The 90-day window cannot show drift.
- The 6B.1 queue wrote 93 baseline alerts with SHAP and observable reason codes. `geographic_inconsistency` appears only as observable evidence. Cases and dispositions stay empty until an investigator opens a case in the operations console or through the workflow API.
