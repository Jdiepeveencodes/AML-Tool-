# Financial crime case studies

Three open alerts from the seed-42 baseline queue, read from `data/processed/sentinel.db` on 2026-12-12. Amounts are the stored integer cents. Accounts are the stored masked numbers. Names, emails, and phone numbers are omitted.

These write-ups are what an investigator can see. They do not say whether the simulator marked the transaction as confirmed fraud. Ground truth stays in `fraud_labels` and is not investigator evidence. The queue as a whole, from `reports/model/metrics.json`, flags 93 of 20,000 stratified test rows: 88 true positives, 5 false positives, and 12 false negatives. That aggregate is not a label for any alert below.

Scores are uncalibrated. Evidence points are a 0–100 observable scale. A model contribution is a SHAP reason, not a conclusion. No case was opened by the queue. Opening one is an investigator action and does not file a SAR or restrict an account.

## Alert 74 — wire, high priority

| Field | Stored value |
|---|---|
| Status | open |
| Channel | wire, wire out, debit |
| Amount | 19,200 cents ($192.00) |
| Timestamp | 2026-02-14 18:39:19 |
| Customer id | 103 |
| Account | `****0135` |
| Region | Northeast |
| Evidence points | 80 (high) |
| Classifier score | 0.9999 |
| Anomaly score | 0.0460 |

Observable evidence: amount deviation, geographic inconsistency, recent profile change, unfamiliar counterparty, unfamiliar device.

Model contribution: amount deviation, amount relative to balance, recent profile change, unfamiliar counterparty, unfamiliar device. Geographic inconsistency is not a model contribution.

An investigator would open the case from the alert queue, read history at or before 2026-02-14 18:39:19, and record a rationale before any disposition. Region is context. It is not a model input.

## Alert 28 — card not present, medium priority

| Field | Stored value |
|---|---|
| Status | open |
| Channel | debit card, card-not-present purchase, debit |
| Amount | 72,000 cents ($720.00) |
| Timestamp | 2026-02-03 21:34:13 |
| Customer id | 1861 |
| Account | `****2514` |
| Region | Midwest |
| Evidence points | 50 (medium) |
| Classifier score | 0.9171 |
| Anomaly score | 0.0533 |

Observable evidence: amount deviation, geographic inconsistency, unfamiliar device.

Model contribution: amount deviation, amount relative to balance, unfamiliar device. Geographic inconsistency is not a model contribution.

The classifier score is lower than alert 74, and the evidence-point band is medium. The two scores are not interchangeable.

## Alert 19 — mobile check deposit, low priority

| Field | Stored value |
|---|---|
| Status | open |
| Channel | mobile check deposit, check deposit |
| Amount | 760,000 cents ($7,600.00) |
| Timestamp | 2026-03-04 22:37:07 |
| Customer id | 4594 |
| Account | `****6238` |
| Region | South |
| Evidence points | 20 (low) |
| Classifier score | 0.8197 |
| Anomaly score | 0.0811 |

Observable evidence: unfamiliar device.

Model contribution: amount deviation, amount relative to balance, unfamiliar device.

This is the largest of the three amounts and the lowest evidence-point band. Amount alone does not set priority. The band is the observable point total, and 20 is below the medium cutoff of 30.

## Queue mix

Open alerts by channel on this book: wire 27, debit card 23, ACH 18, mobile check deposit 13, peer-to-peer 7, ATM 5. Sum of alerted `amount_cents` is 3,217,500 ($32,175.00). That sum includes every alert, which matches the open set here because every alert is still open.
