# Model card

## Status

No model has been trained. Phase 3 has not been approved. This card records the intended comparison and the limits that already apply. It does not report accuracy, AUC, precision, recall, or alert volume, because those numbers do not exist yet.

## Intended use

Later phases may compare Isolation Forest, a random-forest classifier, and logistic regression against a majority-class baseline on the fictional Sentinel book. The purpose is portfolio demonstration and method practice. It is not a deployable fraud decision system.

## Out of scope

The system must not submit suspicious-activity reports, restrict accounts, or make adverse customer decisions. Uncalibrated scores must not be described as probabilities of confirmed fraud. Anomaly scores, classifier probabilities, and operational risk scores stay separate once they exist.

## Training data

Phase 1 provides the baseline book only:

- 99,500 legitimate transactions.
- 500 confirmed-fraud transactions.
- Suspected activity is implemented and is populated in the test profile, not in the baseline book.

The additional 2,000 typology rows are Phase 3. They may be added only to the training partition, after an untouched baseline test set has been split off. Labels live in `fraud_labels` and must not be joined into feature matrices by accident.

## Features

Feature engineering has not been implemented. Planned inputs are point-in-time behavioral measures such as amount versus earlier debits, device familiarity, merchant and counterparty familiarity, geography, channel history, and recent profile changes. Raw customer identifiers and protected demographic attributes are excluded. The Phase 1 diagnostics that check overlap are not a feature store.

## Evaluation plan

When training starts, report measured accuracy, precision, recall, F1, ROC-AUC, average precision, false-positive rate, the confusion matrix, precision at K, alert volume, and confirmed-fraud value identified. Compare supervised models before and after augmentation on the same evaluation book. Select thresholds on validation data. Do not fill this card with target numbers in advance.

## Ethical considerations

See `docs/governance.md`. A false positive is a customer-harm outcome even in a simulation, and geography can proxy for people the simulator happened to place in a region. Human review remains required before any disposition.

## Limitations

The data are synthetic, the fraud rate is designed rather than observed, and opening balances are simplified so that posting can be reconciled. Nothing in the current book measures production performance.
