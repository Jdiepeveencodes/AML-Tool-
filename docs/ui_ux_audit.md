# SENTINEL UI/UX audit — Stage 6A.1

**Status:** Stage 6A.1 complete. Stage 6A.2 (application shell) implemented. Stage 6A.3 (investigation experience) implemented. Stage 6A.4 (analytical experience) implemented. Stage 6A.5 (validation and polish) implemented. There is no later 6A stage.  
**Date inspected:** 2026-12-08  
**App:** Streamlit 1.68.0 at `http://127.0.0.1:8501/` via `dashboard/app.py`  
**Launcher:** `scripts/launch_sentinel_console.bat` (not modified)  
**Live book:** `data/processed/sentinel.db`, profile `baseline`

This is an educational simulation of a fictional bank. Findings below are from the running console, source, and tests. Screens that were not opened are marked as not inspected.

Baseline screenshots: `docs/screenshots/ui_audit/`.

---

## 1. Method

Inspected before writing this file:

- `docs/project_specification.md` section 12 (five console pages)
- Cursor rules for dashboard design, investigation workflow, and Phase 6
- `docs/architecture.md`, `docs/investigation_workflow.md`, `docs/development_log.md`
- `dashboard/app.py` and `src/sentinel/dashboard/{queries,charts,actions}.py`
- `scripts/launch_sentinel_console.bat`
- Integration tests in `tests/integration/test_dashboard.py`
- Live pages: Executive overview, Alert queue, Investigation workspace (all five tabs), Fraud analytics, Model performance

Not claimed as inspected:

- Collapsed-sidebar layout at a narrow viewport
- Empty investigation workspace (this local book already has case `SCB-000001`)
- Disposition and link-alert controls (they appear only after selecting `DISPOSITIONED` or when the account has other open alerts)
- Streamlit Deploy / Main menu internals
- Mobile layout below ~768px

---

## 2. Architecture (as built)

The frontend is **one Streamlit script**, not a component library and not a multipage app.

| Layer | Path | Role |
|---|---|---|
| Presentation | `dashboard/app.py` | Page config, sidebar radio, CSS overlay, five `_render_*` functions |
| Queries / charts / actions | `src/sentinel/dashboard/` | Measured reads, Plotly builders, workflow wrappers |
| Business rules | `src/sentinel/investigations`, `src/sentinel/risk` | Case lifecycle, scores, reason codes |
| Charts | Plotly via `st.plotly_chart` | Companion tables exist on every chart page |

There is no `dashboard/pages/` tree, no `dashboard/components/` package, and no `.streamlit/config.toml`. Reusable presentation helpers in `app.py` are `_format_alert_table`, `_format_money_frame`, `_money`, `_pct`, and `_inject_style`. Styling is a 20-line CSS block with hardcoded navy values (`#0a0e14`, `#0d1219`, `#e8eef6`), not tokens.

Navigation is `st.radio` with five labels that match the specification:

1. Executive overview
2. Alert queue
3. Investigation workspace
4. Fraud analytics
5. Model performance

Those are the only functional pages. Transactions, customer intelligence, risk assessment, audit log, reports, and settings **do not exist as pages**. Their data appears inside other screens (case tabs, queue scores, dataframe CSV buttons, sidebar profile). Stage 6A must not add placeholder routes for them.

The desktop launcher is intact: it resolves the project root, uses `.venv\Scripts\python.exe`, runs `streamlit run dashboard/app.py`, and warns if `data/processed/sentinel.db` is missing.

---

## 3. Live environment observed

| Item | Measured on this machine |
|---|---|
| Transactions | 100,000 |
| Open alerts | 108 (109 total; alert 2 is `linked`) |
| Open investigations | 1 (`SCB-000001`, status `NEW`, account `****0260`) |
| Alerted value KPI | $35,858.12 |
| Queue model | `logistic_regression` / `before_augmentation` |
| Validation threshold | 0.9308 |
| Confirmed share of binary | 0.50% (500 / 100,000) |
| Investigator id | `investigator-demo` |
| Streamlit chrome | Deploy button, Main menu, skip-to-content link |

The local database has already been mutated by opening a case. Fresh baseline after `python -m sentinel.risk.queue` has 109 open alerts and 0 cases.

---

## 4. Screen-by-screen findings

### 4.1 Executive overview

Screenshot: `docs/screenshots/ui_audit/01-overview.png`

**What works**

- Four operational KPIs: transactions monitored, open alerts, open investigations, alerted value.
- Currency formatted as `$35,858.12`.
- Priority queue of 12 open alerts, sorted by evidence points then classifier score.
- Caption states scores are uncalibrated.
- Daily activity chart has a companion table.
- Empty-state copy exists in code if there are no open alerts (not triggered on this book).

**Problems**

1. **Ground truth on the landing page.** The subtitle and the dual-axis chart expose `confirmed_fraud` counts (caption: “500 confirmed / 100,000 transactions”). That is simulated truth from `fraud_labels`, not something an investigator would know before review. It conflicts with “do not expose ground-truth fraud labels as information available before investigation.”
2. **No click-through.** Priority rows are a static dataframe. Selecting a high-risk alert does not open the queue, a preview, or a case.
3. **Dense dual presentation.** The same daily series is a chart and a 90-day table of `day / transactions / confirmed_fraud`. The table uses snake_case headers and integer day counts without thousands separators.
4. **No model snapshot** on the landing page even though queue metrics are available from `load_model_performance`.
5. **No recent investigative activity** besides the open-investigation count of 1.
6. Page title is “Fraud operations overview”; branding elsewhere says SENTINEL / financial crimes intelligence. Hierarchy is a large `st.title` with no application header, breadcrumb, or shield mark.
7. Page icon is the letter `S`, not `docs/assets/sentinel.ico`.

### 4.2 Alert queue

Screenshots: `02-alert-queue.png`, `02b-alert-queue-open-case.png`

**What works**

- Status and channel multiselects (defaults: all values, including `linked` and `open`).
- Minimum evidence-points slider (0–100, step 5).
- Score notes expander distinguishing anomaly, classifier, and operational scores.
- Reason-code chart grouped by observable evidence vs model contribution, with a companion count table.
- “Open investigation” primary button calls `open_alert_case` and stores `selected_case_id`.
- Streamlit dataframe toolbar: search, column visibility, CSV download, fullscreen.
- Empty-filter copy: “No open alerts match the current filters.”

**Problems**

1. **Opening a case does not navigate.** After success the investigator stays on the queue. The workspace reads `selected_case_id` only if they change the radio by hand.
2. **No row preview.** Thirteen columns, including microsecond timestamps (`2026-03-07 14:33:51.000000`) and classifier scores that render as `1` at default precision even though stored values are in `[0.95, 1.0]`.
3. **Missing filters that the spec asked to keep or add, relative to current capabilities.** Present: status, channel, evidence-points floor, built-in table search. Absent: explicit risk/priority filter, date range, transaction type, sort controls beyond the default order, pagination/virtualization, persistent filter keys across page changes, selected-row highlighting, in-table case assignment.
4. **Primary action is at the bottom**, after the reason chart, as a selectbox of numeric alert ids. Investigators cannot act from the highlighted row.
5. **KPI row is model metadata**, not workload (109 alerts, `logistic_regression`, `before_augmentation`, 0.9308). Useful, but snake_case stage names read as dump labels.
6. **Reason codes repeat** (`amount_deviation` as both model contribution and observable evidence). The distinction is correct in data and in the expander, but the table does not label the two sources for a first-time viewer.
7. Live reason table still lists `geographic_inconsistency` under `model_contribution`. After the ethics change, geography is evidence-only. That is a **stale queue artifact**, not a UI bug; regenerating the queue is a data step, not a presentation step. Phase 6B.1 regenerated that queue on 2026-12-12: a fresh book has 39 observable geography reasons and 0 geography `model_contribution` rows. The 6A.5 stills predate that rebuild.

### 4.3 Investigation workspace

Screenshots: `03-investigation-workspace.png` through `03e-investigation-actions.png`

**What works**

- Case picker with number, status, and account.
- Header metrics: status `NEW`, priority `high`, customer id `196`, masked account `****0260`.
- Segment/region caption correctly says they are not model inputs. Emails and phones are withheld.
- Tabs: Transactions, Evidence, Notes, Audit, Actions.
- Notes empty state: “No notes on this case.”
- Actions: next status defaults to the legal transition `TRIAGED`; `Apply transition` is a primary button that calls `transition_case`. Disposition rationale is required in the action layer (tested).
- Audit row exists for `case_opened` with actor `investigator-demo`.

**Problems**

1. **The workspace is a case browser, not an investigation console.** Missing from the header: triggering transaction amount, channel, timestamp, alert id, operational/classifier scores, and reason codes. Those exist on the queue and in `alert_reasons` / `alert_scores`, but `load_case_workspace` does not surface scores or reasons as first-class fields.
2. **Model rationale is not on this page.** Workflow `_attach_reasons` writes reason-code evidence when a case is opened. The Evidence tab opened on `SCB-000001` showed a table of generic rows: “Transaction at or before the alert timestamp.” Linked alert 2 (`wire_out`, $192.00) sat in a second unlabeled table under the same tab. I did not scroll that evidence table to the last row, so later reason-code rows may exist; they were not visible in the first screen.
3. **No device history and no account-event timeline**, although those tables exist in the schema. The workspace query does not load them. Do not invent them in the UI without a query.
4. **Credits and debits are the same color.** Direction is a `transaction_direction` column (`credit` / `debit`) with no sign, color-plus-text treatment, or alignment convention beyond default left-aligned strings and right-ish amounts.
5. **Actions are buried on the last tab.** Disposition, notes, and status change are the primary investigator job; they should be reachable without leaving evidence.
6. **Notes are a dataframe plus a raw text area.** No draft persistence keyed in `st.session_state`. “Add note” is a secondary button. Body is stored; it is not shown as a conversation/timeline.
7. **Audit `details` is a JSON blob** (`{"alert_id": 2, "priority": "high", "status": "NEW"}`). Fine for engineers, weak for a demo.
8. **Caption leaks a Python path:** “Lifecycle actions call `sentinel.investigations.workflow`.”
9. **No confirmation** on status change. `Apply transition` is immediate.
10. Empty workspace copy exists in code (“No cases yet. Open one from the alert queue.”) but was not shown on this book.

### 4.4 Fraud analytics

Screenshots: `04-fraud-analytics.png`, `04b-fraud-analytics-heatmap.png`

**What works**

- Caption reports legitimate 99,500 / confirmed 500 / suspected 0 / binary share 0.50% — measured, not invented.
- Channel chart shows share **and** confirmed counts in the bar labels; the table has transaction counts beside rates.
- Typology bars use measured confirmed counts (card-not-present 120, account takeover 80, …).
- Heatmap of hour × weekday transaction volume with a companion table.
- Chart paper is dark; companion tables are present.

**Problems**

1. This page is **ground-truth analytics**. That is appropriate if labeled as simulated truth for portfolio review. It is not appropriate as an investigator “current risk” view. The title does not say which it is.
2. Wire bar label collides (`148+` overlapping the bar). Plotly `textposition="outside"` on a crowded axis.
3. Snake_case headers (`confirmed_share_percent`, `share_of_confirmed_percent`).
4. Heatmap uses weekday integers in the table (`0`–`6`) while the chart uses Sun–Sat.
5. No date or channel filter on this page.
6. Suspected activity is 0 on the baseline book; the caption reports it, which is correct.

### 4.5 Model performance

Screenshot: `05-model-performance.png`

**What works**

- Caption states figures come from `reports/model/metrics.json`, scores are uncalibrated, thresholds were chosen on validation.
- Queue model / stage / threshold match the investigation workflow document.
- Grouped bars: stratified test F1 and alert volume, before vs after augmentation, including `majority_class` and `isolation_forest`.
- Full comparison table includes accuracy, precision, recall, F1, ROC-AUC, average precision, false-positive rate, validation metrics, and alert volume.
- Queue summary expander holds the measured JSON (not opened fully in this audit; the control is present).

**Problems**

1. Axis title on the F1 chart is the column name `test_f1`. Alert-volume axis is `test_alert_volume`.
2. Model names are snake_case in KPI cards and on the x-axis.
3. Wide table truncates at the right edge; `test_false_positive_rate` is clipped in the default viewport.
4. Selected model is not highlighted in the table.
5. No confusion matrix, precision-at-K, or fraud-value chart on this page. Those metrics live in the JSON/report; the UI does not plot them. Do not invent them — add only if they are already in `metrics.json`.
6. Caption points at a repository path, which is honest for this project and slightly off-tone for a hiring-manager demo.

---

## 5. Cross-cutting evaluation

| Dimension | Current state |
|---|---|
| Visual hierarchy | Dark navy is already enterprise-adjacent. Titles are oversized relative to KPIs. No app header, no shield, Streamlit Deploy chrome competes with content. |
| Navigation | Five radios work and are keyboard reachable. Active state is a red Streamlit radio dot, not a nav item. No groups, no breadcrumbs, no URL per page. |
| Layout consistency | Every page is title → caption → metrics → dataframe/chart. Investigation tabs are the only structure beyond that. |
| Information density | Queue and analytics dump full frames. Overview repeats the daily series. Investigation header under-informs. |
| Accessibility | Skip-to-content exists. Radios and tabs are named. `st.radio(..., label_visibility="collapsed")` hides the group name visually; the accessibility tree still has “Console pages”. Contrast on current colors passes WCAG AA (see §7). Color is the only status cue on the radio. Focus rings are Streamlit default; not verified as 3:1 against `#0a0e14`. |
| Typography | System Streamlit font (not Inter). No `font-variant-numeric: tabular-nums` on money or metrics. |
| Color | Hardcoded navy/blue/red. Primary buttons render **pink/red** (Streamlit default), not the requested `#38BDF8`. Risk words (`high`) are plain text. Charts use `#4f8cff` / `#ef6b6b`, not the 6A tokens. |
| Tables | Snake_case, default alignment, no column_config, no row selection, timestamps untrimmed. CSV export is already there. |
| Filters | Queue filters work and must be kept. They have no stable `key`, so they reset when leaving the page. |
| Investigation workflow | Lifecycle is real and tested. UX splits evidence and action across tabs. Opening a case does not land on the workspace. |
| State persistence | `profile`, `investigator id`, and `selected_case_id` persist. Notes drafts and queue filters do not. |
| Performance | No `st.cache_data` on dashboard queries. Acceptable on this SQLite book; first paint of Plotly is the slow part. Streamlit still executes all tab bodies on each rerun. |
| Responsive layout | `layout="wide"` only. Sidebar collapse exists (`Collapse sidebar`). Not tested at mobile width. |
| Error handling | `DashboardError` → `st.error`. Workflow rejects blank disposition rationales. No inline field validation before submit. |
| Empty states | Queue, overview priority list, notes, and no-cases paths have copy. Not all were visible on this book. |

---

## 6. What not to build

These 6A briefing items have **no backing page or query**. Do not add navigation to them as placeholders.

| Briefing item | Actual home |
|---|---|
| Transactions explorer | Investigation → Transactions tab (evidence-linked rows only, not the full 100k book) |
| Customer intelligence | Case header segment/region/status |
| Risk assessment | Queue scores and reason codes |
| Audit log | Investigation → Audit tab (per case) |
| Reports | Dataframe CSV buttons |
| Settings | Sidebar Profile (`baseline` / `test`) and Investigator id |

A full-book transaction explorer would be a **new query surface** (100,000 rows). If wanted later, it needs an explicit data-layer design (indexed filters, limit, no ground-truth join). It is out of Stage 6A unless approved.

Device history and account events are in the schema and not loaded. Showing them requires a query change plus tests, not CSS.

---

## 7. Contrast (calculated)

WCAG 2.2 contrast for normal text is 4.5:1. Calculated, not eyedropped from a screenshot.

| Pair | Ratio | AA normal text |
|---|---:|---|
| `#F1F5F9` on `#0B1120` (proposed primary) | 17.19 | pass |
| `#94A3B8` on `#0B1120` (proposed secondary) | 7.34 | pass |
| `#38BDF8` on `#0B1120` (proposed accent) | 8.79 | pass |
| `#F1F5F9` on `#1E293B` (proposed surface) | 13.35 | pass |
| `#EF4444` / `#F97316` / `#EAB308` / `#22C55E` on `#0B1120` | 5.00–9.82 | pass as **text** |
| Current `#e8eef6` on `#0a0e14` | 16.57 | pass |
| Current banner `#93a0b4` on `#0a0e14` | 7.30 | pass |

**Do not use yellow or orange as a filled badge with white text.** Use the risk color as text or as a left border, plus the word High / Medium / Low.

---

## 8. Highest-priority usability problems

Ordered by impact on a 3–5 minute hiring-manager demo.

1. **Landing page shows confirmed-fraud labels** before any investigation.
2. **No path from “this alert looks serious” to the case workspace** (no row action, no auto-navigation).
3. **Investigation header omits the triggering alert, amount, and model/evidence rationale.**
4. **Streamlit chrome + untokenized CSS** make the product look like a themed notebook, not an operations console.
5. **Snake_case dumps** (columns, model names, JSON audit details) dominate every table.
6. **Primary actions are pink, far from the evidence**, and lack confirmations.
7. **Queue filters and note drafts reset** when the page changes or reruns.
8. **Credits/debits and risk bands are not distinguished** except by raw strings.

---

## 9. Proposed design (for approval)

Stay on **Streamlit 1.68**. Do not migrate frameworks. Prefer native theme + a small token layer over a rewrite.

### Branding

- Name: **SENTINEL**
- Subtitle: **Financial Crime Intelligence**
- Mark: existing `docs/assets/sentinel.ico` via `st.logo` (not a decorative SVG clone of a vendor product)
- Dark theme first, matching the current console and the requested tokens

### Tokens (presentation only)

Keep these in one place (`.streamlit/config.toml` theme plus a Python token map for Plotly), not copied into each `_render_*`.

| Token | Value |
|---|---|
| App background | `#0B1120` |
| Sidebar | `#111827` |
| Surface | `#1E293B` |
| Primary accent | `#38BDF8` |
| Secondary | `#64748B` |
| Primary text | `#F1F5F9` |
| Secondary text | `#94A3B8` |
| Border | `#334155` |
| Critical / high / medium / low | `#EF4444` / `#F97316` / `#EAB308` / `#22C55E` |

Font: Inter if added as a local/system stack, otherwise Segoe UI / Streamlit sans. Tabular numerals on money and metrics.

### Shell

Use Streamlit `st.navigation` / `st.Page` **or** keep the radio but restyle it as grouped nav. Either way, only the five live pages:

- Workspace: Overview, Alert queue, Investigations
- Intelligence: Fraud analytics, Model performance

Sidebar: logo, subtitle, environment chip (`baseline` · `sentinel.db` · educational simulation), investigator id. Hide or minimize the Streamlit Deploy toolbar via config (`toolbarMode`). Collapse already exists; keep it.

Do **not** add Transactions, Customer intelligence, Risk assessment, Audit log, Reports, or Settings pages.

### Overview

Operational only: purpose line, monitored volume, open alerts, open investigations, flagged (alerted) value, selected model + threshold, priority alerts with **row selection → queue or case**. Move confirmed-fraud time series to Fraud analytics, labeled **simulated ground truth**.

### Alert queue

Keep status, channel, and evidence-point filters. Add (using existing columns): priority filter, transaction type, date range, clear-all, stable widget keys. Use `st.dataframe` selection for a right-hand preview (amount, scores, reason codes for that alert). Primary control: Open investigation on the selected row, then `st.switch_page` / session flag to land on Investigations. Format money, timestamps, and scores (`0.950` not `1`).

### Investigation workspace

Keep the workflow module unchanged. Presentation changes only unless a query is required:

- Case header: number, status, priority (text + color), customer id, masked account, linked alert, amount, channel, time
- Visible distinction: observed evidence vs model contribution vs investigator notes vs (not shown) ground truth
- Tabs or split: Evidence | History | Notes & disposition | Audit
- Disposition remains on the legal transition list; rationale required
- Confirm Apply transition
- Human-readable audit lines; do not pretty-print secrets or PII (none should be there)

Query additions that **do** need approval because they are not presentation-only:

- Load `alert_scores` and `alert_reasons` for the linked alert into the workspace snapshot
- Optional: devices / account_events for the account (schema exists; UI does not)

### Analytics and model

Restyle Plotly to tokens. Sentence-case headers. Keep every measured number. Label analytics as simulated ground truth. Highlight the selected queue model in the comparison table. Do not add metrics that are not in `metrics.json`.

### Demo path (to be written to `docs/demo_walkthrough.md` after 6A.3–6A.4)

Using **only** functions that already exist:

1. Overview purpose + workload KPIs  
2. Open a high-priority alert from the queue  
3. Read transaction history and evidence  
4. Read model vs observable reason codes  
5. Add a note  
6. Transition NEW → TRIAGED → UNDER_REVIEW → DISPOSITIONED with rationale  
7. Open Audit  
8. Open Model performance and point at the measured table  

Target 3–5 minutes. Do not file a SAR, restrict an account, or reveal `fraud_labels` on the operational path.

---

## 10. Implementation plan

### Stage 6A.2 — Application shell (after approval)

- `.streamlit/config.toml` dark theme from the token table
- Shared token/format helpers (money, timestamps, score decimals, labels)
- Branding: logo, subtitle, environment chip, page titles
- Navigation limited to the five live pages; grouped labels only
- Reduce Streamlit toolbar; keep skip-to-content
- Replace deprecated `use_container_width` with Streamlit 1.68 `width="stretch"` where touched
- Tests: page names still present; no new placeholder routes; formatting helpers

### Stage 6A.3 — Investigation experience

- Queue: keep existing filters; add type/date/priority; selection preview; open-and-navigate
- Workspace header and evidence/reason layout
- Notes draft key; confirm disposition/status
- Query change (if approved): scores + reasons on the case snapshot
- Tests: filters still constrain the frame; open case still calls workflow; blank rationale still fails; emails/phones still absent

### Stage 6A.4 — Analytical experience

- Overview without pre-investigation confirmed-fraud series
- Analytics labeled as simulated ground truth; restyled charts
- Model page: readable headers, selected-model emphasis, existing metrics only
- Tests: overview snapshot still returns measured counts; analytics still joins labels only on that page; model table still reads `metrics.json`

### Stage 6A.5 — Validation and polish

- Contrast re-check, keyboard pass, empty states, error copy
- Before/after screenshots beside `docs/screenshots/ui_audit/`
- `docs/demo_walkthrough.md`
- Regression: `ruff check src tests dashboard` and `pytest -q`
- Do not publish, deploy, or push

---

## 11. Test coverage today

| Area | Coverage |
|---|---|
| Dashboard queries, open-case, blank rationale | `tests/integration/test_dashboard.py` |
| App source still contains the five page names | `test_dashboard_app_no_longer_refuses_phase_five` |
| Workflow dispositions | `tests/unit/test_phase4_rules.py` |
| Streamlit widget behavior, navigation, formatting | **none** |
| Visual / accessibility | **none** |

Presentation changes need tests that fail if: a label column appears on the queue, confirmed fraud is shown as an operational KPI on overview (if that recommendation is accepted), money formatting regresses, or a placeholder page name is added.

---

## 12. Approval needed before 6A.2

Please confirm:

1. **Stay on Streamlit** with native theme + tokens (recommended). No React/FastAPI rewrite.
2. **Do not add** Transactions, Customer intelligence, Risk assessment, Audit log, Reports, or Settings nav items.
3. **Move confirmed-fraud charts off Overview** onto Fraud analytics, labeled simulated ground truth.
4. **Allow a workspace query extension** to load linked-alert scores and reason codes (no change to case lifecycle rules).
5. **Defer** a full-book transaction explorer and device/account-event panels unless you want them in 6A.3.

Stage 6A.2 proceeded with the audit defaults: stay on Streamlit, no placeholder nav pages, defer the full-book explorer. Item 4 (workspace scores/reasons) landed in 6A.3. Item 3 (confirmed-fraud off Overview) landed in 6A.4.
