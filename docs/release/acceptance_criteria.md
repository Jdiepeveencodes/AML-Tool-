# Release acceptance criteria

Only `VERIFIED` tracker tasks count. Source existence is not proof.

## Phase 6B (this gate)

- Repository baseline recorded (branch, commit, working tree, Python, dependencies, artifacts).
- Phase 6A status independently classified.
- Architecture inventory compared to `docs/project_specification.md`.
- Capability matrix covers every 6B.03 item with an allowed status.
- Dataset statistics independently calculated from the evaluated book.
- Stored model metrics independently checked (arithmetic and, where run, scored pipelines).
- Isolated investigation walkthrough executed against a copy, not the live book.
- Automated tests, lint, and a dependency security attempt recorded with real commands.
- Security, UI, and performance findings classified CRITICAL / HIGH / MEDIUM / LOW.
- Audit deliverables written. No substantive remediation in 6B.
- Release recommendation is GO, CONDITIONAL GO, or NO-GO.

## Phase 6B.1

- No unresolved CRITICAL findings.
- No unresolved HIGH findings without explicit risk acceptance.
- Core investigation workflows re-verified.
- Dataset integrity and model metrics re-checked where affected.
- Security findings rechecked.
- Release candidate version recommended.

## Phase 6C

- Hosting recommendation with cost, limits, and official-docs citations.
- Portable startup (Windows launcher preserved).
- Public demo data strategy that does not retrain on every start.
- Session isolation design documented.
- Clean-environment test recorded.
- Explicit authorization before push, provision, or deploy.

## Phase 6C.1

- Public URL loads over HTTPS without developer login.
- Core investigation workflow works on the host.
- Displayed metrics match the approved local release.
- Session isolation tested or marked NOT TESTED.
- No sensitive information exposed.

## Phase 6D

- Proposed repository name checked and recorded. The live repository is not renamed.
- Description drafted. The live GitHub description is not changed.
- README states measured figures and the synthetic-data limitation.
- Architecture, model card, case studies, demo script, and media index exist, and the cited figures match `metrics.json`, `queue.json`, or the baseline book.
- Case studies omit names, emails, and phone numbers, and do not assign a ground-truth label to a single alert.
- Release notes include a draft GitHub release. No GitHub Release is created.

## Phase 6D.1

- Fact sheet cites the measured book and queue, and states that the figures are not live-bank performance.
- LinkedIn announcements, Featured copy, resume bullets, website copy, and an interview guide exist as drafts.
- No draft contains a public demo URL, a customer email, or a phone number.
- Nothing is posted or published. The Featured URL is left blank.
- Resume entries do not invent an employer or a job title.

## Phase 6E

- The notebook covers exploratory analysis, the 2,000 additional labeled rows, anomaly detection and classification, visualization, and findings.
- It states that 1,750 of those rows are confirmed and 250 suspected rows stay out of the binary matrix.
- Executed outputs match the measured queue: seed 42, 93 alerts, validation threshold 0.4394141951365077.
- The short findings report is the existing evaluation report.
- The package lists the files to hand in. The agent does not submit them.

## Final

See `docs/release/master_release_plan.md`. Do not start the final report until the developer asks.
