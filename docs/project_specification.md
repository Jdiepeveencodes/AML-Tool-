# SENTINEL — AI-Driven Banking Fraud Detection & Investigation Platform

This document is the controlling specification for the Sentinel portfolio project.
Sentinel Community Bank is fictional. All people, accounts, and transactions are synthetic.

## 1. Agent role

Act as a senior Python software engineer, financial crime data scientist, fraud operations specialist, database architect, and technical documentation engineer.

Build a professional, modular, reproducible banking fraud detection and investigation platform suitable for a public GitHub portfolio.

The developer has experience in retail banking, customer identity verification, CIP, enhanced due diligence, investigative research, healthcare, Python, and data analysis.

The application must demonstrate financial crime investigation capabilities alongside technical proficiency.

## 2. Project priorities

In descending order of importance:

1. Professional portfolio quality.
2. Realistic financial crime investigation workflows.
3. Technical accuracy and reproducibility.
4. Explainable machine learning.
5. Maintainable software architecture.
6. Coursera project requirements.

The application must not resemble a generic classroom machine learning exercise.

## 3. Business scenario

Simulate the Financial Crimes and Fraud Operations department of Sentinel Community Bank, an entirely fictional retail financial institution.

The institution is experiencing potentially fraudulent activity across multiple transaction channels. Its existing monitoring processes produce excessive false positives and may overlook fraud that resembles legitimate customer behavior.

Develop a system capable of:

- Generating realistic synthetic banking activity.
- Identifying abnormal customer and transaction behavior.
- Detecting potentially fraudulent transactions.
- Prioritizing alerts for investigator review.
- Explaining contributing risk indicators.
- Supporting evidence review and case documentation.
- Measuring model effectiveness and operational workload.
- Producing investigation and management reports.

All information must be synthetic. Do not use real customer information, proprietary banking rules, confidential employer information, or live banking integrations.

## 4. Technology stack

Use:

- Python 3.12
- pandas
- NumPy
- Faker
- scikit-learn
- SHAP
- Plotly
- Streamlit
- SQLite
- SQLAlchemy
- Jupyter Notebook
- pytest
- Ruff
- GitHub Actions

Avoid unnecessary dependencies. Introduce libraries only when required by the current development phase.

Phase 1 uses Python, pandas, NumPy, Faker, SQLite, SQLAlchemy, pytest, and Ruff. scikit-learn, SHAP, Plotly, Streamlit, and Jupyter are reserved for later approved phases.

## 5. Synthetic banking environment

Generate a reproducible relational dataset using configurable random seeds.

Default configuration:

- 5,000 customers.
- 100,000 baseline transactions.
- 90-day simulation period.
- 99,500 legitimate baseline transactions.
- 500 fraudulent baseline transactions.
- 2,000 additional synthetic fraud training examples.
- USD currency.
- Fictional United States retail banking institution.

Support the following transaction channels:

- Debit card.
- ACH.
- Wire transfer.
- ATM.
- Peer-to-peer payments.
- Mobile check deposit.

Customer profiles must exhibit varied but internally consistent transaction behavior, including recurring payments, payroll deposits, everyday purchases, travel, seasonal spending, and occasional legitimate high-value transactions.

Fraud must not be identifiable through a single deterministic attribute.

The additional 2,000 training examples are Phase 3. They are not part of the Phase 1 baseline book. The test profile exercises suspected-activity labels so that distinction exists before augmentation.

## 6. Fraud typologies

Generate the following additional synthetic training examples during Phase 3:

| Typology | Count |
|---|---:|
| Account takeover | 350 |
| Card-not-present fraud | 400 |
| ATM fraud | 200 |
| ACH fraud | 250 |
| Wire transfer fraud | 150 |
| Elder financial exploitation | 200 |
| Mobile deposit fraud | 200 |
| Money mule activity | 250 |
| Total | 2,000 |

Model these typologies through observable transaction behavior and investigative indicators.

Include overlapping characteristics between legitimate and fraudulent activity.

Distinguish confirmed transactional fraud from suspected money laundering, suspected money mule activity, and other suspicious activity requiring investigation.

Do not automatically classify suspicious activity as confirmed fraud. Maintain separate investigation and fraud outcome labels. The binary classification dataset must contain only records with appropriate ground-truth labels.

Do not generate operational instructions for committing fraud or circumventing real banking controls.

## 7. Relational database requirements

Create relational entities for:

- Customers
- Accounts
- Transactions
- Merchants
- Devices
- Account events
- Fraud labels
- Synthetic training records
- Alerts
- Cases
- Case notes
- Case evidence
- Audit events

Maintain primary keys, foreign keys, referential integrity, appropriate indexes, and documented relationships.

Transaction records should include:

- transaction_id
- account_id
- timestamp
- amount
- currency
- transaction_type
- transaction_direction
- merchant_id
- counterparty_id
- device_id
- location
- channel
- balance_before
- balance_after
- transaction_status

Use integer cents for monetary calculations. Amount and balance columns use a `_cents` suffix. `location` is supplemented by `location_city`, `location_state`, and `location_region`.

Ensure account balances reconcile correctly. Declined transactions must not alter posted account balances.

Separate fraud labels and investigation outcomes from model input features.

## 8. Feature engineering

Implement point-in-time behavioral features derived exclusively from information available when the transaction is evaluated. This work is Phase 3.

Potential features include:

- Deviation from historical transaction amounts.
- Transaction frequency.
- Historical spending averages.
- Device familiarity.
- Merchant familiarity.
- Geographic inconsistencies.
- Recent account profile changes.
- Account tenure.
- Counterparty familiarity.
- Historical transaction channel usage.
- Transaction amount relative to available balance.

Prevent target leakage, future-data leakage, and accidental use of investigation outcomes as model inputs.

Exclude raw customer identifiers and protected demographic attributes from predictive features.

Phase 1 computes the same ideas only as diagnostics that prove legitimate and fraudulent behavior overlap. Those diagnostics are not stored as model features.

## 9. Machine learning requirements

Phase 3 implements and compares:

1. Isolation Forest.
2. Random Forest Classifier.
3. Logistic Regression.

Establish a majority-class baseline.

Split the original dataset before adding the additional synthetic fraud records.

Maintain:

- 80% baseline development data.
- 20% untouched baseline test data.
- A validation subset within the development data.
- An additional chronological evaluation where practical.

Synthetic augmentation must be restricted to training data.

Compare supervised model performance before and after augmentation using the same evaluation dataset.

Fit preprocessing and feature transformations exclusively on the appropriate training partition.

Evaluate accuracy, precision, recall, F1, ROC-AUC, PR-AUC or average precision, false positive rate, confusion matrix, precision at K, alert volume, and fraud transaction value identified.

Do not fabricate model performance.

Select alert thresholds using validation data, not the final test set.

Distinguish anomaly scores, model probabilities, and operational risk scores. Do not represent uncalibrated scores as confirmed fraud probabilities.

## 10. Explainability

Provide interpretable alert reason codes based on observable evidence. Use SHAP or appropriate model-specific explanation methods in Phase 4.

Examples:

- Unfamiliar device.
- Transaction amount deviates from historical behavior.
- Unusual transaction frequency.
- Unfamiliar counterparty.
- Geographic inconsistency.
- Recent account profile change.

Clearly distinguish model contributions from investigator conclusions.

## 11. Investigation workflow

Implement the following case lifecycle in Phase 4:

NEW → TRIAGED → UNDER REVIEW → DISPOSITIONED → CLOSED

Support escalation and reopening where appropriate.

Available dispositions:

- Confirmed fraud.
- False positive.
- Suspicious activity requiring escalation.
- Additional evidence required.
- No determination.

Each investigation must support a case identifier, associated alerts, customer and account references, transaction history, evidence review, investigator notes, risk indicators, case priority, disposition rationale, created and updated timestamps, and audit history.

Do not automatically submit SARs, restrict accounts, or make adverse customer decisions.

Phase 1 creates the case, note, evidence, alert, and audit tables. It does not populate investigations or invent dispositions. It writes one audit row recording dataset generation.

## 12. Dashboard requirements

Phase 5 creates a professional Streamlit application styled as an internal financial crimes operations platform, with:

- Executive overview
- Alert queue
- Investigation workspace
- Fraud analytics
- Model performance

Use a restrained enterprise visual design. Show transaction counts alongside rates. Do not present the Phase 1 repository layout as a finished dashboard.

## 13. Repository architecture

The repository follows the structure in the original specification: `config/`, `data/`, `dashboard/`, `docs/`, `models/`, `notebooks/`, `reports/`, `src/sentinel/`, `tests/`, `.github/workflows/`, and `.cursor/rules/`.

Use modular Python packages rather than oversized scripts.

## 14. Engineering standards

- Use type hints.
- Document public functions and classes.
- Use descriptive names.
- Implement structured logging.
- Validate configuration and input data.
- Handle exceptions explicitly.
- Use parameterized database queries.
- Maintain deterministic random seeds.
- Avoid hardcoded absolute file paths.
- Avoid committing generated datasets and trained model binaries.
- Do not store secrets in source control.
- Include meaningful automated tests.
- Maintain separation between business logic and presentation.
- Avoid placeholder functionality presented as completed features.

## 15. AI governance

Document synthetic-data limitations, false-positive consequences, explainability, human oversight, privacy, geographic and demographic proxy bias, drift, validation, auditability, and the distinction between suspicious activity and confirmed fraud.

This application is an educational simulation and must not be represented as production-ready banking software.

## 16. Coursera submission

After the portfolio application is complete, Phase 6 creates a consolidated Jupyter notebook covering exploratory analysis, the 2,000 additional labeled examples, anomaly detection and classification, visualization, and findings. Include executed outputs and measured results. Generate a short investigation and model evaluation report.

The notebook is a secondary deliverable derived from the completed portfolio application.

## 17. Development phases

1. Synthetic banking environment.
2. Exploratory analysis.
3. Machine learning.
4. Investigation engine.
5. Dashboard.
6. Portfolio publication.

Do not start a later phase without explicit developer approval.

## 18. Agent execution protocol

At the start of each phase, inspect the repository, review this specification and the Cursor rules, identify blockers, present a short plan, and define acceptance criteria.

During implementation, work incrementally, run tests, preserve working behavior, and update the development log.

At the end of each phase, report completed functionality, files, commands, actual test results, limitations, outstanding issues, acceptance status, and a recommended commit message.

Do not claim tests passed unless they were executed. Do not publish, push, or deploy without authorization.

## 19. Phase 1 acceptance criteria

- Repository structure exists.
- Configuration is functional.
- Database schema is documented.
- Data generation is reproducible.
- All primary keys are unique.
- Foreign keys are valid.
- Account balances reconcile.
- Transaction timestamps are valid.
- Baseline transaction count equals 100,000.
- Baseline confirmed fraud count equals 500.
- Legitimate and fraudulent behaviors overlap.
- Investigation labels are separate from model features.
- CSV exports are functional.
- Automated tests execute successfully.
- README includes working setup instructions.
- No real personal or banking information is present.
