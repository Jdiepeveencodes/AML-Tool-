# Fraud typologies

These descriptions are ground-truth scenario tags for a fictional book. They are stored only on `fraud_labels`. They are not model inputs, and they are not instructions for moving money or evading a control.

Confirmed fraud and suspected activity are different labels. A suspected pattern is not counted as confirmed fraud.

## Why a single attribute is not enough

Legitimate customers also travel, replace a phone, add a payee, deposit a check, and send a wire. The generator forces both classes to contain each of these observable patterns:

- An unfamiliar device, and a device enrolled for more than seven days.
- A transaction outside the customer's home state, and one inside it.
- A debit larger than three times the median of earlier posted debits, and a debit near that customer's usual amount.
- A phone, email, address, or password event in the prior seven days, and activity with no such event.
- A counterparty that was not already on file, and a biller or person that was.

Card-not-present purchases, wires, ATM withdrawals, ACH debits, peer-to-peer transfers, and mobile deposits occur in legitimate activity as well as in confirmed fraud. The decline reasons `invalid_pin`, `customer_canceled`, and `monitoring_hold` are assigned to both classes.

The overlap check fails generation if any of those indicators is one-sided.

## Confirmed-fraud scenarios

The baseline mix below is the weight used for the 500 confirmed-fraud transactions. Smaller profiles use the same weights and still include every typology.

| Typology | Baseline count | Observable scenario |
|---|---:|---|
| account_takeover | 80 | Password reset, newly enrolled device, and an outgoing P2P or wire to a person who was not on file. Some of these stay in the home state and use a usual-sized amount. |
| card_not_present | 120 | Card-not-present purchase. Some use a long-enrolled device, the home state, and a usual amount. Others use no established device and a merchant outside the home state. |
| atm_fraud | 60 | ATM withdrawal outside the home state on a shared ATM terminal. The amount is a round dollar figure that also appears on legitimate ATM withdrawals. |
| ach_fraud | 80 | ACH debit. Some pay a biller already on file for a larger-than-usual amount. Others pay a business that was not on file. |
| wire_transfer_fraud | 50 | Outgoing wire to a new person. Some wires match the customer's usual debit size and have no recent profile change. |
| elder_financial_exploitation | 60 | Recent phone change, a new person payee, and an outgoing wire that is large relative to the customer's own debit history. Age is not stored. The tag describes that scenario, not a demographic attribute. |
| mobile_deposit_fraud | 50 | Mobile check deposit from a newly enrolled device. The amount overlaps legitimate mobile deposits, including deposits the size of that customer's payroll. |

## Suspected activity

These rows use `label_role = suspected_activity` and `is_confirmed_fraud = 0`. They are excluded from the binary classification population.

| Suspicion | What the book shows |
|---|---|
| suspected_money_mule | Incoming peer-to-peer credits from people who were not on file, followed by an outgoing wire of a similar total. The inbound credits stay legitimate. Only the outbound wire is suspected. The pattern is not labeled as confirmed fraud or as proved laundering. |
| suspected_money_laundering | An ATM deposit that is large relative to the customer's usual debit size and unlike the payroll ACH credits on the account. No reporting threshold is encoded. |
| other_suspicious | A recent phone change and a peer-to-peer payment to a new person, without a confirmed-fraud label. |

The test profile contains 16 suspected rows so the separation is exercised. The baseline profile contains none, because its accepted population is 99,500 legitimate transactions and 500 confirmed-fraud transactions. Phase 3 stores 2,000 further typology rows in `synthetic_training_records`. The 250 money-mule rows stay suspected activity and stay out of the binary matrix. The other 1,750 are confirmed fraud and are appended to the training partition only.

## What an investigator would still have to decide

A typology tag is the simulator's ground truth. It is not a case disposition. Phase 4 is where an investigator records confirmed fraud, a false positive, escalation, a request for more evidence, or no determination. The simulation does not file a suspicious-activity report or restrict an account.
