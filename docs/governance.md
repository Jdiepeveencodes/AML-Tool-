# AI governance

Sentinel is an educational simulation of a fictional community bank. It is not production banking software, it is not a control framework, and it is not advice about a real customer.

## Synthetic data limitations

Every customer, merchant, device, and transaction is generated. Names come from Faker. Emails use the reserved `.test` domain. Phones use the `555-010` prefix. Street addresses are `Example Avenue`. Account numbers are masked. Institution names are invented.

The book is internally consistent enough to test pipelines. It is not a sample of real fraud, and performance on it will not transfer to a live portfolio. Customer segments drive spending size. They are product segments, not protected-class labels.

## False positive consequences

A declined or reviewed legitimate transaction costs the customer time and can damage trust. Phase 1 assigns `monitoring_hold` to legitimate debits as well as to confirmed fraud so that a hold is not treated as proof. Later model thresholds must be chosen on validation data and reported with alert volume, not accuracy alone. No Phase 1 output is an adverse customer decision.

## Explainability

Phase 4 stores SHAP contributions and observable reason codes on alerts. A model contribution is labeled `model_contribution`. Observable evidence is labeled `observable_evidence`. Neither is a disposition. Diagnostic indicators describe unfamiliar devices, geography, amount relative to earlier debits, recent profile changes, and new counterparties. Those diagnostics use information available at the transaction time. An investigator records a disposition separately, with a rationale.

## Human oversight

The case tables are empty. Nothing in this phase opens a case, assigns an investigator, or closes an investigation. Confirmed-fraud labels are simulation ground truth for research. They are not a substitute for a person reviewing evidence.

## Data privacy

The repository must not contain real customer data, employer procedures, or live credentials. Generated databases and CSV files are gitignored. Logs record counts and the profile name, not names, emails, or phone numbers. There is no government identifier column.

## Geographic and demographic proxy bias

City, state, and region exist so later maps can show where activity occurred. They are also proxies. A model that uses home region, merchant state, or segment can disadvantage customers because of where they live or how the simulator spends, not because of fraud. Age, sex, race, ethnicity, religion, and national origin are not collected. Elder financial exploitation is tagged from a phone-change and new-payee scenario, not from an age field.

Controls in the current feature matrix:

- Segment, city, state, region, postal code, and raw location fields are forbidden model inputs.
- `geographic_inconsistency` (transaction state ≠ home state) is retained as investigator-facing evidence and operational points only. It is **not** a classifier or anomaly-model input, because on the seed-42 baseline book it fires on about 48% of confirmed-fraud rows and about 0.01% of legitimate rows and would otherwise act as a near-label geography proxy.
- `sentinel.analysis.bias.audit_proxy_risk` reports home-state mismatch rates by label and confirmed-fraud base rates by region and segment for monitoring. Those slices are not training features.

False-positive cost and human disposition remain mandatory before any adverse reading of an alert.

## Model drift

The book is a fixed 90-day window. It cannot show drift. A later monitoring design would need a time split and a comparison of feature and score distributions. That work is not started.

## Model validation

Phase 3 has been fit. Preprocessing is fit inside each model pipeline on that model's training rows. The 1,750 confirmed augmentation rows are appended to training only. Thresholds are chosen on validation. Measured precision, recall, false-positive rate, alert volume, and class counts are in `docs/model_card.md`. Majority accuracy on the stratified test is 0.995 because 100 of 20,000 rows are confirmed fraud. That accuracy is the class mix. Classifier scores in the metrics file are uncalibrated and are not confirmed-fraud probabilities.

## Auditability

SQLite foreign keys are enforced. Label roles are checked in the database so a suspected pattern cannot be stored as confirmed fraud. Generation writes an `audit_events` row with the seed, profile, and row counts. Replacing the database is an explicit regeneration, not an in-place edit.

## Suspicious activity is not confirmed fraud

`suspected_money_mule`, `suspected_money_laundering`, and `other_suspicious` stay on `label_role = suspected_activity` with `is_confirmed_fraud = 0`. The binary dataset drops those rows. The simulation does not file a suspicious-activity report, freeze an account, or treat suspicion as a proved loss.
