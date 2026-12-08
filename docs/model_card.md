# Model card

## Status

Phase 3 training and the Phase 4 alert queue have been run on the baseline book (seed 42, scikit-learn 1.9.1, 100 trees). Training metrics below are copied from `reports/model/metrics.json` after `python -m sentinel.ml.train --profile baseline --n-estimators 100`. Queue figures are copied from `reports/model/queue.json` after `python -m sentinel.risk.queue --profile baseline`. Those files and the fitted pipelines under `reports/model/models/` are gitignored. This card is an educational record of a fictional book. It is not a production fraud system, and it does not authorize a customer decision.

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

After changing the model input set, regenerate `reports/model/metrics.json` with `python -m sentinel.ml.train --profile baseline` before treating the tables below as current.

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
| Isolation Forest | 0.994300 | 0.431373 | 0.440000 | 0.435644 | 0.960354 | 0.377414 | 0.002915 | 102 | 44 | 58 | 56 | 19842 | 2,064,200 | 0.440000 |
| Logistic regression | 0.999450 | 0.908257 | 0.990000 | 0.947368 | 0.999241 | 0.956784 | 0.000503 | 109 | 99 | 10 | 1 | 19890 | 3,170,500 | 0.930000 |
| Random forest | 0.999550 | 0.978947 | 0.930000 | 0.953846 | 0.999988 | 0.997510 | 0.000101 | 95 | 93 | 2 | 7 | 19898 | 3,157,300 | 0.980000 |

Majority ROC-AUC is undefined because every score is the same. Its accuracy is 0.995 because 100 of 20,000 rows are confirmed fraud.

### After adding 1,750 confirmed rows to training

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC | AP | FPR | Alerts | TP | FP | FN | TN | Fraud value (cents) | P@100 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Majority | 0.995000 | 0.000000 | 0.000000 | 0.000000 | undefined | 0.005000 | 0.000000 | 0 | 0 | 0 | 100 | 19900 | 0 | 0.000000 |
| Isolation Forest | 0.995550 | 0.561798 | 0.500000 | 0.529101 | 0.970818 | 0.527711 | 0.001960 | 89 | 50 | 39 | 50 | 19861 | 2,211,800 | 0.510000 |
| Logistic regression | 0.999400 | 0.931373 | 0.950000 | 0.940594 | 0.999145 | 0.968314 | 0.000352 | 102 | 95 | 7 | 5 | 19893 | 3,143,900 | 0.940000 |
| Random forest | 0.999450 | 0.958763 | 0.930000 | 0.944162 | 0.999974 | 0.994690 | 0.000201 | 97 | 93 | 4 | 7 | 19896 | 3,120,500 | 0.960000 |

On this split, augmentation raised Isolation Forest test F1 from 0.435644 to 0.529101 and lowered logistic-regression F1 from 0.947368 to 0.940594 and random-forest F1 from 0.953846 to 0.944162. The supervised models were already near the ceiling of this book before the extra rows were added.

## Chronological test results

Additional evaluation on the latest 20,000 transactions (112 confirmed). Precision at K uses K = 112. Thresholds still come from that split's validation fold.

### Before augmentation

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC | AP | FPR | Alerts | TP | FP | FN | TN | Fraud value (cents) | P@112 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Majority | 0.994400 | 0.000000 | 0.000000 | 0.000000 | undefined | 0.005600 | 0.000000 | 0 | 0 | 0 | 112 | 19888 | 0 | 0.000000 |
| Isolation Forest | 0.992150 | 0.374302 | 0.598214 | 0.460481 | 0.969492 | 0.523744 | 0.005632 | 179 | 67 | 112 | 45 | 19776 | 2,085,800 | 0.544643 |
| Logistic regression | 0.998250 | 0.776978 | 0.964286 | 0.860558 | 0.999724 | 0.956235 | 0.001559 | 139 | 108 | 31 | 4 | 19857 | 2,918,500 | 0.830357 |
| Random forest | 0.999650 | 0.972973 | 0.964286 | 0.968610 | 0.999948 | 0.993731 | 0.000151 | 111 | 108 | 3 | 4 | 19885 | 2,940,900 | 0.973214 |

### After adding 1,750 confirmed rows to training

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC | AP | FPR | Alerts | TP | FP | FN | TN | Fraud value (cents) | P@112 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Majority | 0.994400 | 0.000000 | 0.000000 | 0.000000 | undefined | 0.005600 | 0.000000 | 0 | 0 | 0 | 112 | 19888 | 0 | 0.000000 |
| Isolation Forest | 0.992750 | 0.403509 | 0.616071 | 0.487633 | 0.975907 | 0.590463 | 0.005129 | 171 | 69 | 102 | 43 | 19786 | 2,119,400 | 0.562500 |
| Logistic regression | 0.998500 | 0.841667 | 0.901786 | 0.870690 | 0.999800 | 0.965104 | 0.000955 | 120 | 101 | 19 | 11 | 19869 | 2,801,300 | 0.883929 |
| Random forest | 0.998950 | 0.858268 | 0.973214 | 0.912134 | 0.999274 | 0.977125 | 0.000905 | 127 | 109 | 18 | 3 | 19870 | 2,944,900 | 0.937500 |

On this split, augmentation raised Isolation Forest F1 from 0.460481 to 0.487633 and logistic-regression F1 from 0.860558 to 0.870690. Random-forest F1 fell from 0.968610 to 0.912134.

## Alert queue

The baseline queue uses the supervised model with the best stratified validation F1: logistic regression fit before augmentation. The validation F1 stored for that model is 0.99, and the validation threshold is 0.9308466056539767. On the 20,000-row stratified test fold this threshold flags 109 transactions, the same count as the test alert volume in the comparison above. Isolation Forest from the same stage supplies the anomaly score. Evidence points are a separate 0–100 scale. Details are in `docs/investigation_workflow.md`.

## Ethical considerations

See `docs/governance.md`. A false positive is a customer-harm outcome even in a simulation. Segment and raw geography stay out of the model. Home-state mismatch remains an observable reason for investigators and is audited with `sentinel.analysis.bias`; it is not a model feature. Human review is required before any disposition. The Phase 4 queue writes alerts and reason codes; it does not open cases, set dispositions, file a suspicious-activity report, or restrict an account.

## Limitations

- The data are synthetic. Opening balances are simplified so posting can be reconciled. These metrics do not measure a live bank.
- Confirmed fraud is 0.50% of the book by design. Majority accuracy of 0.995 on the stratified test is the class mix, not detection.
- Random-forest ROC-AUC of 0.999988 before augmentation means the simulator's typology rules are easy to separate from ordinary activity in this feature set. Both classes still share channels. The overlap is incomplete: Phase 2 measured a posted-debit median of 3,386 cents for legitimate rows and 19,200 cents for confirmed fraud.
- Each augmented account is posted with `post_ledger` from a 1,000,000-cent opening balance. Labeled rows see the balance after their own prior debits. History length, tenure, and clock time vary across examples.
- Augmentation did not improve the stratified supervised models. It improved the anomaly model on both splits and the chronological logistic regression.
- Isolation Forest contamination follows the training positive rate. Its score is an anomaly ranking. On the stratified test, precision at the validation F1 threshold is 0.431373 before augmentation and 0.561798 after.
- The 90-day window cannot show drift.
- Phase 4 wrote 109 baseline alerts with SHAP and observable reason codes. Cases and dispositions stay empty until an investigator opens a case in the Phase 5 console or through the workflow API. The Coursera notebook remains Phase 6.
