# Coursera submission package

**Do not submit.** This package was assembled for the developer. It was not uploaded to Coursera.

## Assignment check

Specification section 16 asks for a consolidated notebook derived from the finished application, with exploratory analysis, the 2,000 additional labeled examples, anomaly detection and classification, visualization, findings, executed outputs, and a short investigation and model evaluation report.

| Requirement | Where it is |
|---|---|
| Derived from the application, not a separate analysis | `notebooks/coursera_fraud_detection_workflow.ipynb` imports `sentinel` and reads the baseline book and `reports/model` |
| Exploratory analysis | Notebook section 1 |
| 2,000 additional labeled examples | Notebook section 2. 1,750 confirmed rows are appended to training. 250 suspected money-mule rows are stored and excluded from the binary matrix. They are not relabeled as confirmed fraud |
| Anomaly detection and classification | Notebook section 3 |
| Visualization | Notebook section 4 |
| Findings | Notebook section 6 and `docs/investigation_model_evaluation_report.md` |
| Executed outputs | Re-executed from the project root on 2026-12-12 |

## Execution

Command: `nbclient` on `notebooks/coursera_fraud_detection_workflow.ipynb`, working directory the repository root, project virtual environment. The notebook does not train.

Printed results:

| Check | Output |
|---|---|
| Profile / seed | baseline / 42 |
| Database filename | `sentinel.db` |
| Augmentation rows | 2,000 |
| Queue model | random forest after augmentation |
| Validation threshold | 0.4394141951365077 |
| Stratified test alerts | 93 |
| Cases after the queue | 0 |

The automatic queue does not open cases or restrict accounts.

## What to hand in, when the developer chooses to submit

- `notebooks/coursera_fraud_detection_workflow.ipynb`
- `docs/investigation_model_evaluation_report.md`

Do not submit from this agent. Do not describe the metrics as live-bank performance.
