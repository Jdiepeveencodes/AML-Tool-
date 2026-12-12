# SENTINEL — Master release plan: Phases 6B–6E

This is the authoritative release-management document for Sentinel after Phase 6A. Product requirements remain in `docs/project_specification.md`. Do not execute all release phases at once. Each phase stops at its approval gate.

**Application:** Sentinel  
**Product identity:** Financial Crime Intelligence & Investigation Platform  
**Launcher:** `scripts/launch_sentinel_console.bat`

Developer-reported status (must be independently verified in 6B):

| Phase | Scope | Developer-reported |
|---|---|---|
| 1 | Synthetic banking environment | Complete |
| 2 | Exploratory data analysis | Complete |
| 3 | Machine learning and model evaluation | Complete |
| 4 | Investigation engine | Complete |
| 5 | Functional application | Complete |
| 6 | Portfolio publication (Coursera notebook) | Complete |
| 6A | Enterprise UI/UX modernization | Complete pending 6B verification |
| 6B–6E | Release validation, deployment, publication, academic submission | This plan |

## Priorities (descending)

1. Financial crime investigation portfolio quality.
2. Verified application functionality.
3. Accurate and defensible analytical findings.
4. Realistic investigative workflows.
5. Reliable public deployment.
6. Explainable machine learning.
7. Security, privacy, and responsible AI governance.
8. Professional GitHub documentation.
9. LinkedIn and career positioning.
10. Coursera project completion.

Do not sacrifice professional quality to satisfy minimum academic requirements.

## Global execution rules

Before any phase: inspect the repository, Cursor rules, specification, architecture, development log, validation evidence, Git branch and commit, uncommitted changes, dependencies, and blockers. Define measurable acceptance criteria.

Throughout: preserve working functionality and the existing launcher; avoid unnecessary migrations and dependencies; do not overwrite datasets or models without authorization; run destructive tests only in isolated environments; do not fabricate results; do not treat source existence as proof of function; do not expose real or proprietary banking information; do not silently alter business requirements; keep release documentation synchronized.

Authorization: do not push, create paid hosting, publicly deploy, publish LinkedIn posts, submit Coursera assignments, expose credentials, or pass a phase gate without explicit developer approval.

## Persistent release management

Files:

- `docs/release/master_release_plan.md` (this file)
- `docs/release/release_tracker.md`
- `docs/release/acceptance_criteria.md`
- `docs/release/risk_register.md`
- `docs/release/decision_log.md`
- `docs/release/release_notes.md`
- `docs/release/publication_checklist.md`
- `.cursor/rules/08-release-management.mdc`

Every task has: unique id, phase, description, priority, dependencies, acceptance criteria, status, implementation references, verification evidence, outstanding limitations.

Allowed statuses: `NOT STARTED`, `IN PROGRESS`, `BLOCKED`, `IMPLEMENTED`, `VERIFIED`, `FAILED`, `DEFERRED`. Only `VERIFIED` counts toward release completion.

## Phase 6B — Independent validation and quality assurance

**Objective:** Evidence-based understanding of implemented capabilities, data integrity, model performance, reliability, and publication readiness. **Do not remediate during the initial audit.**

| Task | Work |
|---|---|
| 6B.01 | Repository baseline: Git, Python, dependencies, entry points, artifacts, 6A status |
| 6B.02 | Architecture inventory vs specification; justified deviations |
| 6B.03 | Capability verification matrix (VERIFIED / PARTIAL / FAILED / NOT IMPLEMENTED / NOT TESTED) |
| 6B.04 | Dataset validation vs design targets; integrity; SHA-256 fingerprints |
| 6B.05 | Machine learning validation; reproduce stored metrics; leakage checks |
| 6B.06 | Operational model evaluation (alerts, missed fraud, workload) |
| 6B.07 | Isolated end-to-end investigation walkthrough |
| 6B.08 | Automated tests, lint, dependency security |
| 6B.09 | UI/UX regression vs 6A (document defects; no unapproved redesign) |
| 6B.10 | Security and privacy review |
| 6B.11 | Performance baseline |
| 6B.12 | Audit deliverables under `reports/release_validation/` and `docs/release_validation.md` |

**6B gate:** Present verified capabilities, dataset statistics, model results, tests, security findings, deployment blockers, corrective actions, and GO / CONDITIONAL GO / NO-GO. Stop.

## Phase 6B.1 — Remediation and regression testing

Convert audit findings to tasks. Fix critical and high first. Medium/low deferred only with documented approval. Regression-test after each correction. Prepare a release candidate. Stop for approval before deployment preparation.

## Phase 6C — Deployment preparation and public hosting

Hosting assessment, portability, dependencies, public demo data, session isolation, demonstration mode, CI, clean-environment test, deployment docs. **Do not push, provision, or deploy without authorization.**

## Phase 6C.1 — Live application acceptance testing

Public URL, HTTPS, smoke tests, session isolation, reliability. Screenshots from the hosted app only. GO / CONDITIONAL GO / NO-GO. Stop before public promotion.

## Phase 6D — GitHub repository and professional portfolio

Proposed name: `sentinel-financial-crime-intelligence`. Branding: SENTINEL — Financial Crime Intelligence & Investigation Platform. Tagline: Detect. Investigate. Explain. README, architecture, model card, case studies, demo script, media, draft release. Stop before GitHub publication.

## Phase 6D.1 — LinkedIn and professional launch package

Fact sheet, announcements, resume entries, interview guide. **Do not publish or post.**

## Phase 6E — Coursera project submission

Notebook `notebooks/coursera_fraud_detection_workflow.ipynb` derived from the verified application. Execute in a clean environment. Do not submit on the developer’s behalf.

## Final release completion

`reports/final_release/` summary, acceptance matrix, statistics, fact sheet, limitations, future development, manifest.

Definition of done: operational app; verified investigation workflows; validated dataset; reproducible model results; critical security findings resolved; isolated public demo; public access; evidence-supported claims; GitHub docs complete; promotional materials complete; Coursera notebook executable; acceptance criteria reviewed.

## Initial execution

1. Inspect the repository.
2. Verify Phase 6A status.
3. Save this plan.
4. Create the persistent release rule.
5. Create the tracker and decompose every phase into tasks.
6. Identify dependencies and publication blockers.
7. Establish the repository baseline.
8. Begin Phase 6B only.
9. Stop at the Phase 6B approval gate.
