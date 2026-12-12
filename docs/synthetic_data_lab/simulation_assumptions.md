# Simulation assumptions

The book is a fictional US retail bank. Currency is USD. Amounts are integer cents. Opening balances are segment-sized and large enough that a decline is a status, not an overdraft. Posted debits and credits move the balance. Declined rows keep the balance unchanged. Negative posted balances are rejected.

Customers have a stable behavioral profile: typical debit, payroll size, home location, enrolled device, familiar merchants, and payees. Segment labels (`mass_market`, `affluent`, `student`, `small_business`) change those sizes. They are not used as a fraud rule, and the model input list still excludes segment.

Channels are debit card, ACH, wire, ATM, peer-to-peer, and mobile check deposit. Payroll, bills, purchases, travel, new devices, and high-value legitimate rows are part of the history. Fraud scenarios reuse the existing typology drafts. Those drafts are labels for training. They are not procedures for committing fraud.

Suspicious money-mule, money-laundering, and other unresolved patterns stay on `label_role = suspected_activity` with `is_confirmed_fraud = 0`.

The simulator does not emit internal transfers, branch transactions, or reversals. It does not group several transactions into one incident id. Overlap between legitimate and fraudulent behavior is required whenever confirmed fraud is present. A book with no confirmed fraud is a legitimate-only edge case.

Nothing in the lab measures the book against a live institution. The quality report says so.
