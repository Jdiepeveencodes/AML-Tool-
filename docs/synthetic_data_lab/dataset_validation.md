# Dataset validation

A dataset is published only when the existing frame checks pass and the generated counts match the allocation.

Those checks cover:

- Transaction, label, legitimate, confirmed-fraud, and suspected counts.
- Primary keys and foreign keys, including SQLite `foreign_key_check`.
- Posted balances in cents, and declines that do not change the balance.
- Timestamps inside the simulation window.
- Label role, confirmed-fraud flag, typology, and suspicion consistency.
- No label columns on `transactions`.
- Shared channels, types, and decline reasons when confirmed fraud is present.
- Behavioral overlap on both classes when confirmed fraud is present.

The statistical summary then records missingness, amount ranges, typology counts, and a warning if one categorical value sits on every confirmed-fraud row and on no legitimate row. Duplicate transaction ids or label columns on the transaction table reject the dataset.

Failure writes `manifest.json` and `quality_report.json` with status `REJECTED` and removes `sentinel.db`. Success writes the same reports with status `VALIDATED`, plus SHA-256 fingerprints of `transactions.csv`, `fraud_labels.csv`, and the database file.
