# Release decision log

| Date | Decision | Rationale | Status |
|---|---|---|---|
| 2026-12-08 | Adopt Phases 6B–6E as the release program after 6A. Specification §17 still ends at Phase 6. | Developer supplied `master_release_plan.md` and instructed: begin 6B only; stop at the 6B gate. | Active |
| 2026-12-08 | 6B is audit-only. No substantive remediation, dataset overwrite, model retrain, push, or deploy. | Plan §Phase 6B: “Do not perform substantive remediation during the initial audit.” | Active |
| 2026-12-08 | Independent holdout at full baseline scale (new seed, 100k book, full train) is out of 6B. Reproduce stored metrics from `metrics.json` arithmetic plus scored joblib pipelines on the existing seed-42 book when practical. Optional test-profile seed-99 walkthrough is isolated. | Full regeneration would overwrite or duplicate large artifacts and is a 6B.1/6C data-strategy choice. | Active |
| 2026-12-08 | Write audit evidence under `reports/release_validation/` (gitignored by `reports/**`) and a commitable summary at `docs/release_validation.md`. | Plan requires those paths; `.gitignore` currently drops `reports/**` except `.gitkeep`. Changing gitignore is 6B.1. | Active |
| 2026-12-08 | Do not start 6B.1, 6C, 6D, or 6E in this pass. | Initial execution instruction item 9–10. | Superseded 2026-12-12 for 6B.1 only |
| 2026-12-12 | Start 6B.1 remediation. Do not start 6C, deploy, or push a public release. | Developer moved to the next phase after the 6B gate and signed in so the repository could be updated. | Active |
| 2026-12-12 | Keep `reports/**` gitignored, including `reports/release_validation/`. | REL-006. Measured summaries belong in `docs/`. Model binaries, the SQLite book, and local audit JSON stay uncommitted. | Active |
| 2026-12-12 | Defer medium findings: alerted-value KPI (R-08), no Streamlit AppTest (R-09), and the nbconvert advisory. | 6B.1 fixes critical and high code defects. These were not accepted as 6B.1 code changes. | Active |
| 2026-12-12 | Leave shared-SQLite hosting (R-02) and gitignored deploy artifacts (R-03) open for 6C. Do not host. | Explicit risk acceptance for the 6B.1 gate. They remain high deployment blockers. | Superseded for R-02 by the 6C session copy. R-03 stays open |
| 2026-12-12 | Start Phase 6C preparation. Do not provision, deploy, or push `main`. | Developer approved the next phase after 6B.1. | Active |
| 2026-12-12 | Demonstration mode is off unless `SENTINEL_DEMO` is set. | Local single-user launch keeps the shared book. Public hosts must opt in. | Active |
| 2026-12-12 | Start Phase 6C.1 on a temporary HTTPS tunnel. Do not provision Render, push `main`, or start 6D. | Developer said to start the next phase. No Render account was available. The tunnel is an acceptance probe, not the durable host. | Active |
| 2026-12-12 | Local testing uses `python -m sentinel.launch --local`. Do not treat it as a deploy. | Developer asked to host on this machine for testing only. Loopback plus demonstration mode. The public tunnel is not the test host. | Active |
| 2026-12-12 | NO-GO for Phase 6D after the local-host review. | 6C.1 is not VERIFIED. The public tunnel is stopped. Demonstration copies are owner-only. Wait for explicit approval. | Superseded 2026-12-12 by explicit approval to draft 6D only |
| 2026-12-12 | Start Phase 6D as a draft portfolio package. Do not rename, publish, post, or start 6D.1. | Developer said to start the next phase after the NO-GO. 6C.1 stays unverified. The package is documents in this repository. | Superseded for 6D.1 only by the later approval to draft the launch package |
| 2026-12-12 | Start Phase 6D.1 as drafts. Do not post, publish, or start 6E. | Developer said to start the next phase. LinkedIn copy stays in the repository. | Superseded. Developer canceled the LinkedIn package |
| 2026-12-12 | Cancel Phase 6D.1. Do not post the drafts. | Developer canceled the LinkedIn launch package. Drafts remain marked CANCELED. | Active |
| 2026-12-12 | Testing gate passed, so start Phase 6E. Do not submit to Coursera. | `ruff` clean, `pytest` 71 passed, launch check succeeded. Notebook re-executed. | Active |
| 2026-12-12 | Make the GitHub repository public. Write a new LinkedIn post. Do not revive the canceled 6D.1 drafts. | Developer asked to publish this git entry as a portfolio piece. | Active |
