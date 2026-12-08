# Data dictionary

Sentinel Community Bank is fictional. Monetary columns are integer US cents. Timestamps are naive UTC. Generated CSV and SQLite files are not committed.

Phase 1 fills the banking tables and `fraud_labels`. `synthetic_training_records`, `alerts`, `cases`, `case_notes`, and `case_evidence` are created empty. `audit_events` receives one `dataset_generated` row.

## customers

| Column | Key | Description |
|---|---|---|
| customer_id | PK | Surrogate key. Not a model feature. |
| full_name | | Faker name. Synthetic. |
| email | unique | `customer{id}@sentinel-community.test`. |
| phone | | `555-010-{id}`. Not a dialable number. |
| street_address | | `{id} Example Avenue`. Not a real address. |
| city | | Simulated US city from a fixed list. |
| state | | USPS state code paired with `city`. |
| postal_code | | Synthetic code, not a USPS ZIP. |
| region | | West, Midwest, South, or Northeast. |
| segment | | `mass_market`, `affluent`, `student`, or `small_business`. Product segment, not a protected class. |
| customer_since | | Relationship start, before the simulation window. |
| status | | `active` in Phase 1. |

No age, date of birth, sex, race, ethnicity, religion, national origin, or government identifier is stored.

## accounts

| Column | Key | Description |
|---|---|---|
| account_id | PK | Surrogate key. |
| customer_id | FK customers | Owner. |
| account_type | | `checking` or `savings`. |
| account_number_masked | | `****` plus four digits. The full number is not stored. |
| opened_at | | After `customer_since` and before the first transaction. |
| status | | `active`. |
| currency | | `USD`. |
| opening_balance_cents | | Balance at the start of posting. |
| current_balance_cents | | Balance after the last posted transaction. Savings accounts with no activity keep the opening balance. |

Every customer has one checking account. About 35 percent also have a savings account. Phase 1 posts activity on checking accounts only. Opening balances are intentionally large so assigned declines, not insolvency, determine status. The ledger still declines a debit that the balance cannot fund.

## merchants

| Column | Key | Description |
|---|---|---|
| merchant_id | PK | Surrogate key. |
| merchant_name | | Synthetic business name. |
| mcc | | Public merchant-category code used as a category label. |
| category | | Grocery, fuel, restaurant, pharmacy, electronics, department store, travel, or home improvement. |
| city, state, region | | Merchant location. |

## counterparties

| Column | Key | Description |
|---|---|---|
| counterparty_id | PK | Surrogate key. |
| counterparty_type | | `payroll_processor`, `biller`, `person`, or `business`. |
| display_name | | Synthetic name. |
| institution_name | | One of Northwind Clearing, Harborlight Payments, Redcedar Transfer, Lakeshore Settlement, or Brightline Custodian. |
| city, state, region | | Counterparty location. |

## devices

| Column | Key | Description |
|---|---|---|
| device_id | PK | Surrogate key. |
| customer_id | FK customers, nullable | Null for shared ATM terminals. |
| device_type | | `mobile_app`, `online_banking`, or `atm_terminal`. |
| os_family | | `ios`, `windows`, `android`, or `atm_firmware`. |
| fingerprint | unique | `sim-atm-*` or `sim-device-*`. Not a hardware identifier. |
| first_seen_at | | Cannot be after a transaction that uses the device. |
| enrolled_at | nullable | Customer enrollment time. Null for ATM terminals. |

A customer-enrolled device is treated as familiar only when it has been enrolled for at least seven days before the transaction. That rule is a diagnostic, not a stored feature.

## account_events

| Column | Key | Description |
|---|---|---|
| event_id | PK | Surrogate key. |
| account_id | FK accounts | Account the event belongs to. |
| customer_id | FK customers | Customer the event belongs to. |
| counterparty_id | FK counterparties, nullable | Set for `payee_on_file`. |
| event_type | | `payee_on_file`, `phone_change`, `password_reset`, `email_change`, `address_change`, or `device_bound`. |
| event_at | | May precede the simulation window for payees already on file. |
| channel | | `system`, `mobile`, or `online`. |
| details | | Short JSON naming the event type. No procedure text. |

Index: `(account_id, event_at)`.

## transactions

This table has no fraud-label columns.

| Column | Key | Description |
|---|---|---|
| transaction_id | PK | Surrogate key, assigned in timestamp order. |
| account_id | FK accounts | Checking account. |
| timestamp | | Inside the simulation window. |
| amount_cents | | Positive integer cents. Direction carries the sign. |
| currency | | `USD`. |
| transaction_type | | `purchase`, `card_not_present_purchase`, `ach_debit`, `ach_credit`, `wire_out`, `wire_in`, `atm_withdrawal`, `atm_deposit`, `p2p_sent`, `p2p_received`, or `check_deposit`. |
| transaction_direction | | `debit` or `credit`. |
| merchant_id | FK merchants, nullable | Card acceptors. |
| counterparty_id | FK counterparties, nullable | ACH, wire, and P2P endpoints. |
| device_id | FK devices, nullable | Enrolled device, new device, or ATM terminal. Null means no established device. |
| location | | `City, ST`. |
| location_city, location_state, location_region | | Parts of `location` for later maps. |
| channel | | `debit_card`, `ach`, `wire`, `atm`, `p2p`, or `mobile_check_deposit`. |
| balance_before_cents | | Posted balance immediately before this row. |
| balance_after_cents | | Equal to `balance_before_cents` when status is `declined`. |
| transaction_status | | `posted` or `declined`. |
| decline_reason | nullable | `invalid_pin`, `customer_canceled`, `monitoring_hold`, or `insufficient_funds`. |

Indexes: `(account_id, timestamp)`, `timestamp`, `channel`.

A posted debit subtracts `amount_cents`. A posted credit adds it. Declined rows do not change the running balance. The same decline reasons are assigned to legitimate and confirmed-fraud debits so the reason is not a label.

## fraud_labels

| Column | Key | Description |
|---|---|---|
| fraud_label_id | PK | Surrogate key. |
| transaction_id | FK transactions, unique | One label per transaction. |
| is_confirmed_fraud | | 1 only for `label_role = confirmed_fraud`. |
| fraud_typology | nullable | Set only for confirmed fraud. |
| suspicion_type | | `none`, `suspected_money_mule`, `suspected_money_laundering`, or `other_suspicious`. |
| label_role | | `legitimate`, `confirmed_fraud`, or `suspected_activity`. |
| label_source | | `baseline_simulation` in Phase 1. |
| labeled_at | | Simulation end. |

A database check rejects a row that mixes these roles. For example, a suspected mule cannot have `is_confirmed_fraud = 1`.

Index: `label_role`.

## synthetic_training_records

Generation leaves this table empty. `python -m sentinel.ml.train` replaces its rows with the Phase 3 augmentation set. Columns: `training_record_id`, `typology`, `label_role`, `suspicion_type`, `is_confirmed_fraud`, `source`, `random_seed`, `created_at`, `scenario`. Money-mule rows use `label_role = suspected_activity` and `is_confirmed_fraud = 0`.

## alerts

Generation leaves this table empty. `python -m sentinel.risk.queue` replaces unlinked rows. Columns: `alert_id`, `transaction_id`, `account_id`, `case_id`, `status`, `assigned_to`, `created_at`. Status is `open` until an investigator links the alert to a case, when it becomes `linked`. Scores are not columns on this table.

## alert_scores

One row per score kind. `score_kind` is `classifier_score`, `anomaly_score`, or `operational_risk_score`. `classifier_score` is an uncalibrated model score. `anomaly_score` is the Isolation Forest score, with higher meaning more anomalous. `operational_risk_score` is integer evidence points from 0 to 100. The three values are not confirmed-fraud probabilities.

## alert_reasons

`reason_code` is one of `unfamiliar_device`, `amount_deviation`, `unusual_frequency`, `unfamiliar_counterparty`, `geographic_inconsistency`, `recent_profile_change`, or `amount_relative_to_balance`. `source` is `observable_evidence` or `model_contribution`. `contribution` is the SHAP sum for a model contribution and null for observable evidence. A reason is not an investigator conclusion. `geographic_inconsistency` is observable evidence only; it is not a model input, so it does not receive a SHAP contribution.

## cases

The queue does not insert cases. An investigator opens one with `sentinel.investigations.workflow`. Allowed `status` values: `NEW`, `TRIAGED`, `UNDER_REVIEW`, `DISPOSITIONED`, `CLOSED`, `ESCALATED`, `REOPENED`.

Allowed `disposition` values, written only with a rationale: `confirmed_fraud`, `false_positive`, `suspicious_activity_requiring_escalation`, `additional_evidence_required`, `no_determination`.

Other columns: `case_id`, `case_number`, `customer_id`, `account_id`, `priority`, `disposition_rationale`, `created_at`, `updated_at`, `closed_at`.

## case_notes

Written when an investigator adds a note. Columns: `note_id`, `case_id`, `author`, `body`, `created_at`. The application log records the note id, not the body.

## case_evidence

Written when a case is opened. Columns: `evidence_id`, `case_id`, `evidence_type`, `reference_table`, `reference_id`, `description`, `created_at`. Transaction evidence is limited to rows at or before the alert timestamp. `risk_indicator` points at observable evidence. `model_contribution` points at a SHAP reason and is not a conclusion.

## audit_events

| Column | Key | Description |
|---|---|---|
| audit_event_id | PK | Surrogate key. |
| event_type | | `dataset_generated` in Phase 1. |
| entity_type | | `simulation`. |
| entity_id | | Profile name, such as `baseline`. |
| actor | | `sentinel.generate`. |
| event_at | | Simulation end. |
| details | | JSON counts and seed. No customer attributes. |

## Profiles

| Profile | Customers | Legitimate | Confirmed fraud | Suspected activity | Transactions |
|---|---:|---:|---:|---:|---:|
| test | 50 | 460 | 24 | 16 | 500 |
| baseline | 5,000 | 99,500 | 500 | 0 | 100,000 |

Both profiles use a 90-day window ending `2026-03-31T23:59:59` and seed `42`, unless the CLI overrides the seed. Suspected-activity generation is implemented. The baseline book keeps the specified 99,500 / 500 split, and the test profile is where suspicion labels are populated.
