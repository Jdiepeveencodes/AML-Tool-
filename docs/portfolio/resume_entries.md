# Resume project entries

Project bullets only. No employer, title, or employment dates are invented here. Paste under a project heading the developer already uses.

## Heading

SENTINEL — Financial Crime Intelligence & Investigation Platform. Educational simulation for a fictional community bank. Not a production AML system.

## Bullets

- Built a reproducible synthetic book of 100,000 transactions and 5,000 customers (seed 42), with amounts in integer cents and confirmed fraud stored only in a separate label table.
- Compared majority class, isolation forest, logistic regression, and random forest before and after augmentation. The selected queue is random forest after augmentation: validation F1 0.94, threshold 0.4394, 93 alerts on a 20,000-row stratified test (88 true positives, 5 false positives, 12 false negatives).
- Kept the threshold decision on the validation fold. Test metrics were not used to choose it. Classifier scores stay uncalibrated and separate from an anomaly score and from 0–100 evidence points.
- Excluded geography, segment, and contact fields from model inputs. Geographic inconsistency remains observable evidence on 39 alerts and is not a model-contribution reason.
- Shipped a Streamlit investigation console: open a case, review evidence and history, and record a disposition with a rationale. The workflow does not file a suspicious-activity report or restrict an account.
- Isolated demonstration sessions so one browser's cases are not written into the shared book. Local testing binds to loopback.

## One-line version

Synthetic financial-crime console: 100,000-transaction book, random-forest queue (validation F1 0.94, 93 test alerts), and an investigator workflow that does not file a SAR.
