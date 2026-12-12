# Release decision log

| Date | Decision | Rationale | Status |
|---|---|---|---|
| 2026-12-08 | Adopt Phases 6B–6E as the release program after 6A. Specification §17 still ends at Phase 6. | Developer supplied `master_release_plan.md` and instructed: begin 6B only; stop at the 6B gate. | Active |
| 2026-12-08 | 6B is audit-only. No substantive remediation, dataset overwrite, model retrain, push, or deploy. | Plan §Phase 6B: “Do not perform substantive remediation during the initial audit.” | Active |
| 2026-12-08 | Independent holdout at full baseline scale (new seed, 100k book, full train) is out of 6B. Reproduce stored metrics from `metrics.json` arithmetic plus scored joblib pipelines on the existing seed-42 book when practical. Optional test-profile seed-99 walkthrough is isolated. | Full regeneration would overwrite or duplicate large artifacts and is a 6B.1/6C data-strategy choice. | Active |
| 2026-12-08 | Write audit evidence under `reports/release_validation/` (gitignored by `reports/**`) and a commitable summary at `docs/release_validation.md`. | Plan requires those paths; `.gitignore` currently drops `reports/**` except `.gitkeep`. Changing gitignore is 6B.1. | Active |
| 2026-12-08 | Do not start 6B.1, 6C, 6D, or 6E in this pass. | Initial execution instruction item 9–10. | Active |
