# Data governance

Lab datasets are synthetic. They are not a feed of customer activity, and they are not a production monitoring system.

Each dataset has one id, one purpose, and one status. Purposes are `BASELINE`, `VALIDATION`, `LOCKED_TEST`, `INDEPENDENT_HOLDOUT`, `STRESS_TEST`, `DRIFT_TEST`, and `DEMONSTRATION`. `TRAINING_AUGMENTATION` is refused in this stage so those rows cannot be mixed into a baseline book by the lab.

Statuses are `GENERATING`, `VALIDATING`, `VALIDATED`, `REJECTED`, and `ARCHIVED`. A `VALIDATED` registry entry cannot be overwritten. Changing the name, description, purpose, seed, or any count produces a new id. The previous directory stays in place.

The manifest stores the seed, generator version, schema version, git commit when git is available, requested percentages, actual counts, validation outcome, limitations, intended use, and file fingerprints. That metadata is not a model feature.

The seed-42 baseline book, its published metrics, and the training pipeline are unchanged by creating a lab dataset.
