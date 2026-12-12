# Sentinel console demo walkthrough

Educational simulation of a fictional bank. Target time is 3–5 minutes. Use the baseline book and the recorded Phase 4 queue. Do not file a SAR, restrict an account, or treat suspected activity as confirmed fraud. Ground-truth labels stay off the operational pages.

For a local portfolio review, launch with `scripts/launch_sentinel_local.sh` or `python -m sentinel.launch --local`. That binds to `127.0.0.1:8502` and gives the browser a private copy of the book. The Windows double-click launcher remains `scripts/launch_sentinel_console.bat`. Keep the profile on `baseline`. The guided script with the measured figures is `docs/portfolio/demo_script.md`.

## 1. Overview — operational workload

Open **Executive overview**.

Read the purpose line: this page is monitored volume, not investigator ground truth. Note transactions monitored, open alerts, open investigations, and alerted value. The queue model, stage, and validation threshold come from the recorded queue report. Daily activity is transaction counts only. Click a high-priority Alert ID if you want to jump straight to an investigation; otherwise continue to the queue.

## 2. Queue — open a high-priority alert

Open **Alert queue**.

Keep Status, Channel, and evidence-point filters. Optionally set Priority to `high`. Select an open alert in **Alert id** and choose **Open investigation**. Classifier, anomaly, and evidence-point scores stay distinct. Reason codes are labeled observable evidence or model contribution; they are not dispositions.

## 3. Workspace — history and evidence

The console lands on **Investigation workspace** for that case.

Read the header: case status, priority, customer id, masked account, linked alert, amount, channel, and time. History is limited to activity known at or before the alert timestamp. Debits display as negative amounts with a separate direction label.

## 4. Reason codes — observed vs model

On the **Evidence** tab, read observable evidence on the left and model contribution on the right. Model contributions are SHAP or observable-derived reason codes, not investigator conclusions. Ground-truth labels are not loaded here. Emails and phone numbers are withheld.

## 5. Note

Open **Notes & disposition**. If the case has no notes, the empty state says so. Add a short operational note. Drafts persist on this case key. The note is stored on the case; it does not file a SAR.

## 6. Lifecycle

Still on **Notes & disposition**, move the case **NEW → TRIAGED → UNDER_REVIEW**. Confirm each transition. Then choose **DISPOSITIONED**, pick an allowed disposition (for a demo, `false positive` or `additional evidence required` is appropriate unless the evidence supports another listed outcome), and enter a rationale. A blank rationale is rejected. Confirm the dialog. The action records a workflow event only; it does not restrict the account.

## 7. Audit

Open **Audit**. Summaries show event type, actor, and status changes. Rationale wording and note text are omitted from the summary lines.

## 8. Model performance — measured table

Open **Model performance**.

The comparison table is copied from `metrics.json`. The queue-selected model and stage are marked Selected. Classifier scores are uncalibrated. Thresholds were chosen on validation, not on the test fold. Do not treat a highlighted bar as a confirmed-fraud probability.

Stop here. Do not present Fraud analytics as investigator evidence; that page is simulated ground truth from `fraud_labels` for portfolio review.
