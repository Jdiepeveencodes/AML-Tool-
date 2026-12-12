# Interview preparation

Talking points for the developer. These are not a script to recite as production experience. If a question assumes a live bank, say the book is synthetic.

## What to say in the first minute

Sentinel is a fictional community-bank console. I generated 100,000 transactions with seed 42, kept confirmed fraud in a separate table, and compared four models. The queue is the random forest with the best validation F1 after augmentation: 0.94, threshold about 0.4394, 93 alerts on the 20,000-row test. An investigator opens a case from an alert. The software does not file a SAR or freeze an account.

## Questions and answers

**Why not lead with accuracy?**

Five hundred of 100,000 rows are confirmed fraud. A model that never alerts is about 99.5 percent accurate and detects nothing. I report precision, recall, F1, and alert volume. Test F1 for the selected model is 0.911917, with 88 true positives, 5 false positives, and 12 false negatives.

**Where was the threshold chosen?**

On the validation fold, by maximum F1, with ties preferring higher precision and then fewer alerts. The test fold was not used to pick it.

**Why is geography absent from the model?**

In this simulator, geographic inconsistency concentrates on confirmed-fraud rows. It remains an observable reason for the investigator, on 39 alerts. It is not a model input and not a model-contribution reason. Segment is also excluded, because student and affluent labels can stand in for age and income. There is no age field.

**What are the three scores on an alert?**

A classifier score from the random forest, an anomaly score from isolation forest, and integer evidence points from 0 to 100. They are labeled separately. The classifier score is uncalibrated. It is not a probability of fraud.

**How is money stored?**

Integer cents. A displayed dollar amount is that integer divided for the screen. Posted debits and credits are checked against the cent movement.

**What happens when someone opens a case?**

The Phase 4 workflow creates the case, links the alert, and can move it through triage, review, and a disposition. A disposition requires a rationale. Demonstration mode copies the book per browser, so one visitor's case is not written to the shared file. A full page reload starts a new copy, so the case does not survive refresh. That limitation is open.

**What does alerted value mean?**

$32,175.00 is the sum of every alerted transaction, not only the alerts that are still open. On the pristine book those sets are the same, because the queue created 93 open alerts and 0 cases.

**What would you not claim?**

Live detection performance, a public production URL, or that the repository has been renamed. The proposed name is `sentinel-financial-crime-intelligence`. The GitHub repository is still private `AML-Tool-`.

## A case to walk

Alert 74: wire out, 19,200 cents ($192.00), 80 evidence points, account masked `****0135`, customer id 103. Observable evidence includes geographic inconsistency. Model contribution does not. Do not say whether the simulator labeled that row as fraud. The label is not shown to the investigator.
