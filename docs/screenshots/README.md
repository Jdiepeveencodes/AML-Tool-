# Portfolio screenshots

Aggregate demonstration images for the Sentinel educational simulation.

- Charts and KPI cards are built from measured baseline figures.
- No customer names, emails, phone numbers, or investigator note text appear in these files.
- Regenerate with `python scripts/build_phase6_portfolio.py` after refreshing the baseline book, training, and alert queue.

## UI/UX audit baselines (Stage 6A.1)

Live Streamlit captures from 2026-12-08, stored in `docs/screenshots/ui_audit/`. These are before-modernization references, not polished portfolio stills.

## Live acceptance (Phase 6C.1)

Hosted captures from the temporary HTTPS check on 2026-12-12, stored in `docs/screenshots/live_acceptance/`. The address was a Cloudflare quick tunnel to the local demonstration process. It is not a durable host. No customer names, emails, phone numbers, or investigator note text.

| File | Screen |
|---|---|
| `live_acceptance/01-overview.png` | Fresh session, release metrics |
| `live_acceptance/02-workspace-opened.png` | Case opened from alert 74 |
| `live_acceptance/03-workspace-evidence.png` | Geography under observable evidence |
| `live_acceptance/04-other-session-overview.png` | Second browser, still 0 investigations |
| `live_acceptance/05-other-session-workspace.png` | Second browser, no cases |
| `live_acceptance/06-model-performance.png` | Model performance |
| `live_acceptance/07-reload-overview.png` | Reload returned a fresh copy |

## After modernization (Stage 6A.5)

Live Streamlit captures stored in `docs/screenshots/ui_audit/after/`. No customer names, emails, phone numbers, or investigator note text. Notes, audit, and disposition-action stills from 6A.1 were not recaptured, because those tabs can show note text.

| File | Screen |
|---|---|
| `after/01-overview.png` | Executive overview |
| `after/02-alert-queue.png` | Alert queue (filters, table, reason codes) |
| `after/03-investigation-workspace.png` | Investigation workspace · Evidence |
| `after/04-fraud-analytics.png` | Fraud analytics (including heatmap) |
| `after/05-model-performance.png` | Model performance |

| File | Screen |
|---|---|
| `01-overview.png` | Executive overview |
| `02-alert-queue.png` | Alert queue (filters and table) |
| `02b-alert-queue-open-case.png` | Alert queue (reason codes and open-case action) |
| `03-investigation-workspace.png` | Investigation workspace · Transactions |
| `03b-investigation-evidence.png` | Investigation workspace · Evidence |
| `03c-investigation-notes.png` | Investigation workspace · Notes |
| `03d-investigation-audit.png` | Investigation workspace · Audit |
| `03e-investigation-actions.png` | Investigation workspace · Actions |
| `04-fraud-analytics.png` | Fraud analytics |
| `04b-fraud-analytics-heatmap.png` | Fraud analytics (same page, heatmap in view) |
| `05-model-performance.png` | Model performance |
