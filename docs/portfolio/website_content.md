# Portfolio website content

Draft copy. Do not publish a site from this file. Do not add a public demo URL. The console for review is local: `http://127.0.0.1:8502` after `scripts/launch_sentinel_local.sh`.

## Hero

SENTINEL

Financial Crime Intelligence & Investigation Platform

Detect. Investigate. Explain.

An educational console for a fictional community bank. Measured models, separate reason codes, and a case workflow. Not a production AML system.

## Project summary

Sentinel generates a seed-42 retail book of 100,000 transactions and 500 confirmed-fraud labels. Labels are not columns on the transaction table. A comparison of four models selects a random forest trained after augmentation. That model flags 93 of 20,000 held-out test rows. Validation F1 is 0.94. The threshold, 0.4394, was chosen on the validation fold.

The operations console shows the open queue, the evidence behind an alert, and a case the investigator opens. Observable evidence and model contribution are different lists. Geography is only on the observable list. A disposition requires a rationale. Nothing in the workflow files a suspicious-activity report or restricts an account.

## Three points

1. **Detect.** The queue is a measured classifier, an anomaly score, and integer evidence points. They are not one blended probability.
2. **Investigate.** History is limited to what was known at the alert time. Accounts are masked. Emails and phone numbers are not shown.
3. **Explain.** A model contribution is a reason code, not a conclusion. Ground truth stays off the investigator page.

## Limitations to keep on the page

The book is synthetic. High accuracy on this book is partly the class mix and partly typology rules that are easier to separate than live customer behavior. There is no durable public deployment. The repository name on GitHub is still `AML-Tool-`.

## Case teasers

Use the three write-ups in `docs/portfolio/case_studies.md`: a $192.00 wire at 80 evidence points, a $720.00 card-not-present purchase at 50 points, and a $7,600.00 mobile deposit at 20 points. Do not add a fraud label to any one of them.
