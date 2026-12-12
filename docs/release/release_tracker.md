# Release tracker

**Overall:** LinkedIn package canceled. Phase 6E notebook executed and not submitted. 6C.1 tasks are not VERIFIED. Seven canceled 6D.1 tasks are in neither the VERIFIED nor the Remaining column. Only VERIFIED counts.

Progress (task counts, not story points):

| Phase | Total | VERIFIED | Remaining |
|---|---:|---:|---:|
| Release infra | 6 | 5 | 1 |
| 6B | 12 | 12 | 0 |
| 6B.1 | 4 | 4 | 0 |
| 6C | 10 | 10 | 0 |
| 6C.1 | 5 | 0 | 5 |
| 6D | 10 | 10 | 0 |
| 6D.1 | 7 | 0 | 0 |
| 6E | 5 | 5 | 0 |
| Final | 1 | 0 | 1 |
| **All** | **60** | **46** | **7** |

Statuses: NOT STARTED · IN PROGRESS · BLOCKED · IMPLEMENTED · VERIFIED · FAILED · DEFERRED · CANCELED

## Release infrastructure

| ID | Phase | Description | Priority | Deps | Status | Evidence |
|---|---|---|---|---|---|---|
| REL-001 | Infra | Save master plan | High | — | VERIFIED | `docs/release/master_release_plan.md` |
| REL-002 | Infra | Cursor rule 08 | High | REL-001 | VERIFIED | `.cursor/rules/08-release-management.mdc` |
| REL-003 | Infra | Tracker + criteria + risk + decisions | High | REL-001 | VERIFIED | `docs/release/` |
| REL-004 | Infra | Decompose all 6B–6E tasks | High | REL-003 | VERIFIED | this file |
| REL-005 | Infra | Identify publication blockers | High | REL-003 | VERIFIED | `risk_register.md` |
| REL-006 | Infra | Gitignore vs `reports/release_validation/` | Medium | REL-003 | DEFERRED | 6B.1 decision |

## Phase 6B

| ID | Description | Priority | Deps | Status | Evidence |
|---|---|---|---|---|---|
| 6B-01 | Repository baseline and 6A verification | High | REL-004 | VERIFIED | `docs/release_validation.md` |
| 6B-02 | Architecture inventory vs spec | High | 6B-01 | VERIFIED | `docs/release_validation.md` |
| 6B-03 | Capability matrix | High | 6B-02 | VERIFIED | `capability_matrix.csv` |
| 6B-04 | Dataset validation + fingerprints | High | 6B-01 | VERIFIED | `dataset_validation.json` |
| 6B-05 | ML validation | High | 6B-04 | VERIFIED | `model_validation.json` |
| 6B-06 | Operational model metrics | High | 6B-05 | VERIFIED | `operational_model_metrics.csv` |
| 6B-07 | Isolated investigation walkthrough | High | 6B-03 | VERIFIED | `investigation_walkthrough.md` |
| 6B-08 | Automated tests, lint, dependency scan | High | 6B-01 | VERIFIED | `test_results.md` |
| 6B-09 | UI/UX regression | Medium | 6B-03 | VERIFIED | `ui_ux_regression.md` |
| 6B-10 | Security and privacy | High | 6B-01 | VERIFIED | `security_review.md` |
| 6B-11 | Performance baseline | Medium | 6B-03 | VERIFIED | `performance_baseline.md` |
| 6B-12 | Audit deliverables + gate recommendation | High | 6B-01–11 | VERIFIED | `docs/release_validation.md`; awaiting developer gate |

Acceptance for each 6B task: the named deliverable exists, numbers come from executed commands or SQL, and status is not PARTIAL counted as VERIFIED.

## Phase 6B.1

| ID | Description | Priority | Deps | Status | Evidence |
|---|---|---|---|---|---|
| 6B1-01 | Remediation planning from findings | High | 6B-12 | VERIFIED | `docs/development_log.md` Phase 6B.1 |
| 6B1-02 | Corrective implementation | High | 6B1-01 | VERIFIED | Retrain and queue rebuild; R-01 mitigated |
| 6B1-03 | Regression testing | High | 6B1-02 | VERIFIED | `ruff` clean; `pytest` 61 passed |
| 6B1-04 | Release candidate package | High | 6B1-03 | VERIFIED | `docs/release/release_notes.md` 0.2.0rc1 |

## Phase 6C

| ID | Description | Priority | Deps | Status | Evidence |
|---|---|---|---|---|---|
| 6C-01 | Hosting architecture assessment | High | 6B1-04 | VERIFIED | `docs/release/hosting_assessment.md` |
| 6C-02 | Environment portability | High | 6C-01 | VERIFIED | `scripts/launch_sentinel_console.sh`; Windows `.bat` kept |
| 6C-03 | Dependency management | High | 6C-02 | VERIFIED | pinned `requirements.txt`; CI installs the same set |
| 6C-04 | Public demonstration data strategy | High | 6C-01 | VERIFIED | prebuilt snapshot; launch refuses to train |
| 6C-05 | Public session isolation | High | 6C-04 | VERIFIED | `sentinel.demo`; unit tests; local demo console |
| 6C-06 | Demonstration mode | Medium | 6C-05 | VERIFIED | `SENTINEL_DEMO=1` |
| 6C-07 | Deployment configuration | High | 6C-01 | VERIFIED | `config/demo.env.example`; `docs/release/deployment.md` |
| 6C-08 | Continuous integration | Medium | 6C-03 | VERIFIED | `.github/workflows/ci.yml` |
| 6C-09 | Clean-environment deployment test | High | 6C-02–07 | VERIFIED | fresh venv, 67 passed; not a public host |
| 6C-10 | Deployment documentation | Medium | 6C-09 | VERIFIED | `docs/release/deployment.md` |

## Phase 6C.1 (temporary HTTPS check; durable host not provisioned)

| ID | Description | Priority | Deps | Status | Evidence |
|---|---|---|---|---|---|
| 6C1-01 | Public access | High | 6C-10 | BLOCKED | Temporary HTTPS tunnel loaded with no login. Render was not provisioned. Not VERIFIED. |
| 6C1-02 | Functional smoke | High | 6C1-01 | IMPLEMENTED | Fresh session matched the release metrics and opened a case. Host is not durable, so not VERIFIED. |
| 6C1-03 | Session isolation testing | High | 6C1-01 | IMPLEMENTED | Second browser stayed at 93 alerts and 0 cases. Shared book stayed at 0 cases. |
| 6C1-04 | Reliability (no unauthorized load test) | Medium | 6C1-01 | IMPLEMENTED | One reload returned the release metrics. The open case did not survive that reload. No load test. |
| 6C1-05 | Public release evidence | High | 6C1-02 | IMPLEMENTED | `docs/development_log.md` Phase 6C.1 and `docs/screenshots/live_acceptance/`. 6D not started. |

## Phase 6D (drafted, not published)

| ID | Description | Priority | Deps | Status | Evidence |
|---|---|---|---|---|---|
| 6D-01 | Repository identity / name availability | High | 6C1-05 | VERIFIED | `docs/portfolio/repository_identity.md`. Name not applied |
| 6D-02 | Repository description | Medium | 6D-01 | VERIFIED | Draft in that file. Live GitHub description unchanged |
| 6D-03 | Repository hygiene | High | 6B-10 | VERIFIED | No tracked database, model binary, or private key |
| 6D-04 | Professional README | High | 6B-12 | VERIFIED | `README.md` branding and measured links |
| 6D-05 | Architecture documentation | Medium | 6B-02 | VERIFIED | `docs/architecture.md` console and demo session section |
| 6D-06 | Verified model card | High | 6B-05 | VERIFIED | `docs/model_card.md` re-read against `metrics.json` |
| 6D-07 | Financial crime case studies | High | 6B-07 | VERIFIED | `docs/portfolio/case_studies.md` from the baseline queue |
| 6D-08 | Guided portfolio demonstration | Medium | 6B-07 | VERIFIED | `docs/portfolio/demo_script.md` |
| 6D-09 | Screenshot and media package | Medium | 6C1-05 | VERIFIED | `docs/portfolio/media_package.md` indexes existing stills |
| 6D-10 | GitHub release preparation (draft only) | Medium | 6D-04 | VERIFIED | Draft in `docs/release/release_notes.md`. No GitHub Release |

## Phase 6D.1 (canceled, not posted)

The developer canceled this package. The drafts stay in the repository with a cancellation banner. They are not VERIFIED and must not be posted.

| ID | Description | Priority | Deps | Status | Evidence |
|---|---|---|---|---|---|
| 6D1-01 | Verified professional fact sheet | High | 6B-12 | CANCELED | `docs/portfolio/fact_sheet.md` |
| 6D1-02 | LinkedIn announcements (do not post) | Medium | 6D1-01 | CANCELED | `docs/portfolio/linkedin_announcements.md` |
| 6D1-03 | LinkedIn Featured project | Medium | 6D1-02 | CANCELED | `docs/portfolio/linkedin_featured.md` |
| 6D1-04 | Resume project entries | Medium | 6D1-01 | CANCELED | `docs/portfolio/resume_entries.md` |
| 6D1-05 | Portfolio website content | Medium | 6D1-01 | CANCELED | `docs/portfolio/website_content.md` |
| 6D1-06 | Interview preparation | Medium | 6D1-01 | CANCELED | `docs/portfolio/interview_guide.md` |
| 6D1-07 | Launch package deliverables | Medium | 6D1-02–06 | CANCELED | `docs/portfolio/launch_package.md` |

## Phase 6E (executed, not submitted)

| ID | Description | Priority | Deps | Status | Evidence |
|---|---|---|---|---|---|
| 6E-01 | Assignment requirements verification | High | 6B-12 | VERIFIED | `docs/portfolio/coursera_submission.md` |
| 6E-02 | Consolidated Jupyter notebook | High | 6E-01 | VERIFIED | `notebooks/coursera_fraud_detection_workflow.ipynb` |
| 6E-03 | Notebook execution verification | High | 6E-02 | VERIFIED | Re-executed 2026-12-12: seed 42, 2,000 augmentation rows, 93 alerts, 0 cases |
| 6E-04 | Short findings report | High | 6E-03 | VERIFIED | `docs/investigation_model_evaluation_report.md` |
| 6E-05 | Academic submission package (do not submit) | High | 6E-04 | VERIFIED | `docs/portfolio/coursera_submission.md`. Not submitted |

## Final

| ID | Description | Priority | Deps | Status |
|---|---|---|---|---|
| REL-FIN | Final release completion report | High | 6D-10, 6D1-07, 6E-05, 6C1-05 | NOT STARTED |

## Publication blockers (current)

1. No durable host. Phase 6C.1 ran on a temporary HTTPS tunnel. Render was not provisioned, and that tunnel is not the release URL.
2. The prebuilt book and model reports are gitignored (R-03). A clone alone cannot serve the demo.
3. A full browser reload starts a new private copy, so an open case does not survive refresh.
4. No authorization to publish the repository, rename it, post the canceled LinkedIn drafts, or submit the Coursera notebook.
