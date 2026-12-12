# Professional fact sheet

Draft for the developer. Not posted. Not a public product page. Figures were re-read from `reports/model/metrics.json`, `reports/model/queue.json`, and the seed-42 baseline book on 2026-12-12. They describe a fictional bank.

## Identity

SENTINEL — Financial Crime Intelligence & Investigation Platform.

Tagline: Detect. Investigate. Explain.

Sentinel Community Bank is fictional. The software is an educational simulation. It is not a production AML system. It does not connect to a live bank, file a suspicious-activity report, or restrict an account.

## What was built

A Python operations console over a synthetic retail book. Point-in-time features feed a model comparison. The selected queue scores a held-out test fold, stores three kinds of score, and separates observable evidence from model contribution. An investigator can open a case, add a note, and record a disposition with a rationale. The console does not decide the case.

## Measured book

| Item | Value |
|---|---|
| Seed | 42 |
| Customers | 5,000 |
| Transactions | 100,000 |
| Legitimate labels | 99,500 |
| Confirmed fraud | 500 |
| Suspected activity in the book | 0 |
| Money | Integer cents |
| Window end | 2026-03-31 |

Augmentation stores 2,000 extra rows. 1,750 confirmed examples are appended to training only. 250 suspected money-mule examples are stored and excluded from the binary matrix. Validation and test transaction ids do not change.

## Measured queue

Selected on stratified validation F1: random forest after augmentation.

| Item | Value |
|---|---|
| Validation F1 | 0.94 |
| Validation threshold | 0.4394141951365077 (the console shows 0.4394) |
| Stratified test rows | 20,000, of which 100 are confirmed fraud |
| Test alerts | 93 |
| Test F1 | 0.911917 |
| Test precision / recall | 0.946237 / 0.88 |
| Confusion matrix | 88 true positives, 5 false positives, 12 false negatives, 19,895 true negatives |
| Confirmed-fraud value on true positives | 3,048,100 cents |
| Open alerts on the shared book | 93 |
| Cases created by the queue | 0 |
| Alerted value | $32,175.00 (3,217,500 cents), the sum of every alerted transaction |

Classifier scores are uncalibrated. The threshold was chosen on the validation fold, not the test fold. Evidence points are a separate 0–100 scale. Geographic inconsistency is observable evidence on 39 alerts and is not a model contribution.

## What not to claim

- These metrics are not live-bank detection rates. The simulator's typology rules are easier to separate from ordinary activity than a production book.
- Majority-class accuracy near 0.995 is the class mix, not detection.
- Alerted value does not drop when an alert leaves the open queue. That KPI sums every alerted transaction.
- There is no durable public URL. A temporary HTTPS check was recorded and then stopped.
- The repository is still private and is still named `AML-Tool-`. The proposed name `sentinel-financial-crime-intelligence` has not been applied.
- The book and the fitted models are not in Git. A clone cannot serve the console until those files are present.

## Where the numbers live

`docs/model_card.md`, `docs/investigation_workflow.md`, `docs/portfolio/case_studies.md`, and `docs/portfolio/demo_script.md`.
