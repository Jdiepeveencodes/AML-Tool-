# AI governance

Sentinel is an educational simulation of a fictional community bank. It is not production banking software, it is not a control framework, and it is not advice about a real customer.

## Synthetic data limitations

Every customer, merchant, device, and transaction is generated. Names come from Faker. Emails use the reserved `.test` domain. Phones use the `555-010` prefix. Street addresses are `Example Avenue`. Account numbers are masked. Institution names are invented.

The book is internally consistent enough to test pipelines. It is not a sample of real fraud, and performance on it will not transfer to a live portfolio. Customer segments drive spending size. They are product segments, not protected-class labels.

## False positive consequences

A declined or reviewed legitimate transaction costs the customer time and can damage trust. Phase 1 assigns `monitoring_hold` to legitimate debits as well as to confirmed fraud so that a hold is not treated as proof. Later model thresholds must be chosen on validation data and reported with alert volume, not accuracy alone. No Phase 1 output is an adverse customer decision.

## Explainability

Phase 1 does not explain a model score, because no model has been trained. Diagnostic indicators describe unfamiliar devices, geography, amount relative to earlier debits, recent profile changes, and new counterparties. Those diagnostics use information available at the transaction time. They are not investigator conclusions. Phase 4 must keep model contributions separate from the disposition a person records.

## Human oversight

The case tables are empty. Nothing in this phase opens a case, assigns an investigator, or closes an investigation. Confirmed-fraud labels are simulation ground truth for research. They are not a substitute for a person reviewing evidence.

## Data privacy

The repository must not contain real customer data, employer procedures, or live credentials. Generated databases and CSV files are gitignored. Logs record counts and the profile name, not names, emails, or phone numbers. There is no government identifier column.

## Geographic and demographic proxy bias

City, state, and region exist so later maps can show where activity occurred. They are also proxies. A model that uses home region, merchant state, or segment can disadvantage customers because of where they live or how the simulator spends, not because of fraud. Age, sex, race, ethnicity, religion, and national origin are not collected. Elder financial exploitation is tagged from a phone-change and new-payee scenario, not from an age field. Phase 3 features must not add those attributes back through proxies without saying so in the model card.

## Model drift

The book is a fixed 90-day window. It cannot show drift. A later monitoring design would need a time split and a comparison of feature and score distributions. That work is not started.

## Model validation

No model has been fit. When Phase 3 starts, preprocessing must be fit on the training partition only, augmentation must stay out of the untouched test book, and thresholds must be chosen on validation data. Metrics must be measured and written down. They must not be invented. Accuracy on a 0.5 percent fraud rate is not an operational result. Precision, recall, false-positive rate, and alert volume have to be reported with the class counts.

## Auditability

SQLite foreign keys are enforced. Label roles are checked in the database so a suspected pattern cannot be stored as confirmed fraud. Generation writes an `audit_events` row with the seed, profile, and row counts. Replacing the database is an explicit regeneration, not an in-place edit.

## Suspicious activity is not confirmed fraud

`suspected_money_mule`, `suspected_money_laundering`, and `other_suspicious` stay on `label_role = suspected_activity` with `is_confirmed_fraud = 0`. The binary dataset drops those rows. The simulation does not file a suspicious-activity report, freeze an account, or treat suspicion as a proved loss.
