# Generation methodology

A lab request states the baseline transaction count, customer count, duration, seed, fraud percentage, and suspicious-activity percentage. Legitimate activity is the remainder. Those three percentages are the class mix. They are converted to integers with the largest-remainder method in `allocation.distribute_exact`. The integers are required to sum to the baseline count.

Fraud typology percentages, and suspicious-activity percentages, are allocated the same way. When every typology weight is positive and the count can cover every typology, each typology receives one row before the remainder is distributed. That matches the verified generator. A percentage map that does not sum to 100 is rejected.

The lab then calls the existing world builder and activity simulator. World generation and transaction generation each draw from `numpy` Generator seeded with the request seed. They are separate streams. The same seed, generator version, schema version, and dependency set reproduce the same transaction and label files.

Additional training rows are not mixed into that count. The manifest records how many were requested and states that they were excluded.

Dataset bytes are written under the lab root, staged, and published only after validation. The published baseline file `data/processed/sentinel.db` is not a legal lab target.
