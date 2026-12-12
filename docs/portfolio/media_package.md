# Screenshot and media package

Still images already in the repository. No new capture was made for Phase 6D. None of these files are a durable public deployment.

## Hosted acceptance stills

`docs/screenshots/live_acceptance/` was captured on 2026-12-12 from a temporary HTTPS tunnel in front of the demonstration console. The tunnel is stopped. Use these stills as evidence of that check, not as the current public URL.

| File | What it shows |
|---|---|
| `01-overview.png` | Fresh session: 100,000 transactions, 93 open alerts, 0 investigations, random forest, threshold 0.4394 |
| `02-workspace-opened.png` | Case opened from alert 74 |
| `03-workspace-evidence.png` | Geographic inconsistency under observable evidence |
| `04-other-session-overview.png` | Second browser still at 0 investigations |
| `05-other-session-workspace.png` | Second browser has no cases |
| `06-model-performance.png` | Measured comparison, random forest selected |
| `07-reload-overview.png` | Reload returned a fresh copy at 93 alerts and 0 investigations |

## Local console and chart stills

`docs/screenshots/ui_audit/after/` are local Streamlit captures from the console modernization. `docs/screenshots/*.png` beside that folder are aggregate charts rebuilt by `scripts/build_phase6_portfolio.py` from the measured book. The index is `docs/screenshots/README.md`.

Do not crop a note, an email, or a phone number into a new still. The case studies in `docs/portfolio/case_studies.md` are the text companion and omit those fields.
