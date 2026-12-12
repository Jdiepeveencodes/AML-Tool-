# Synthetic data lab implementation plan

The lab adds a controlled way to request a new synthetic book. It does not replace `data/processed/sentinel.db`, and it does not change model training or the console.

## What already exists

These modules stay the generator. The lab calls them.

| Concern | Existing module |
|---|---|
| Exact integer allocation | `src/sentinel/data/allocation.py` |
| Customers, accounts, devices, merchants, counterparties | `src/sentinel/data/world.py` |
| Connected histories, channels, fraud scenarios, suspicion | `src/sentinel/data/activity.py` |
| Cent ledger, declines that do not post | `src/sentinel/data/ledger.py` |
| Labels kept off the transaction table | `src/sentinel/data/labels.py` |
| Keys, balances, overlap, label rules | `src/sentinel/data/validate.py` |
| Persist and CSV export | `src/sentinel/data/generate.py` |
| Profile counts and seed | `src/sentinel/config.py`, `config/settings.yaml` |

`CustomerBehavior` is the behavioral profile. Segments vary typical debit, payroll, and opening balance. They are not demographic inputs to a fraud decision. Overlap patterns (`travel`, `new_device`, `profile_change`, `new_counterparty`, `high_value`) put unusual but legitimate activity on non-fraud accounts.

Confirmed fraud, suspected activity, and legitimate activity are separate `label_role` values. Suspected rows stay out of `binary_classification_labels`.

The verified baseline remains 100,000 transactions and 500 confirmed-fraud rows at seed 42. Augmentation of 1,750 confirmed rows and 250 mule rows still happens only in `sentinel.ml.augment` during training, and only on the training fold.

## What this stage adds

- `generation_config.py` validates bounds and allocates class and typology counts with the largest-remainder method. Percentages that do not sum to 100 are rejected and are not rescaled.
- `generation_engine.py` writes each dataset under a lab directory. The dataset id is a hash of the request, seed, generator version, and schema version. A validated id is returned again instead of being overwritten. A different request gets a new id.
- `dataset_registry.py` and `dataset_manifest.py` record status, provenance, fingerprints, and the requested configuration.
- `statistical_validator.py` summarizes counts, missingness, amounts, and label-proxy warnings. It does not claim the book matches a real population.

`generate_book` accepts optional exact typology counts. When those arguments are omitted, the verified weight tables are used, so existing profiles keep their allocation.

A book may contain zero confirmed-fraud rows. The fraud-only overlap and channel rules then do not apply. A positive fraud count still has to be large enough to share every covered transaction type with legitimate activity.

## What this stage refuses

Custom channel mixes, missing-data rates, drift severity, and an unusual-legitimate prevalence are rejected. The verified simulator already owns those behaviors. Ignoring a requested percentage would be a silent change.

`TRAINING_AUGMENTATION` is not generated here. `additional_training_records` is stored on the manifest and excluded from the baseline transaction count.

Internal transfers, branch transactions, reversals, and multi-transaction incident groups are not instruments in the current schema. The transaction id is the incident key.

No dashboard controls and no training-code changes are part of this stage.

## Acceptance mapping

Exact counts, class allocations, typology allocations, invalid percentages, seed reproducibility, keys, balances, declines, label separation, manifests, versioning, and rejection of a failed build are covered by `tests/unit/test_generation_lab.py` and the existing generation tests. The maximum 100,000-row book is accepted by configuration and is not regenerated in the test run.
