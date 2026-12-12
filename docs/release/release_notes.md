# Release notes

Recommended release candidate: **0.2.0rc1**. `pyproject.toml` stays at `0.1.0` until that candidate is accepted. This is not a public release.

## 0.2.0rc1 — 2026-12-12

- Regenerated the seed-42 baseline book, comparison, and alert queue without `geographic_inconsistency` in model inputs.
- Queue model is random forest after augmentation: validation F1 0.94, threshold 0.4394141951365077, 93 stratified-test alerts, 0 cases.
- Geography remains observable evidence (39 alerts) and is not a model contribution.
- Model card, investigation workflow, evaluation report, and Coursera notebook findings match that run.
- Shared SQLite and missing committed artifacts still block a public host. Deployment is not part of this candidate.
