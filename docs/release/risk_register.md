# Release risk register

Opened during 6B setup. Likelihood/impact are qualitative until the audit fills evidence.

| ID | Risk | Phase | Likelihood | Impact | Mitigation | Status |
|---|---|---|---|---|---|---|
| R-01 | Geography stored as `model_contribution` and present in fitted joblib inputs despite current source excluding it | 6B / 6B.1 | Confirmed, then removed by the 2026-12-12 retrain | High (explainability + docs mismatch) | Retrain + rebuild queue in 6B.1 | Mitigated |
| R-02 | Public demo would share one SQLite book; visitors can change cases | 6C / 6C.1 | High | High | `SENTINEL_DEMO=1` copies the book per browser. Two browsers on a temporary HTTPS URL stayed isolated, and the shared book stayed at 0 cases. A reload starts a new copy. | Confirmed on a temporary URL |
| R-03 | `reports/**` and databases/models are gitignored; hosted deploys lack artifacts unless a data strategy exists | 6C | High | High | Place the prebuilt snapshot on a persistent disk. Startup does not train | Open |
| R-04 | Windows OneDrive path and `.bat` launcher are local-only | 6C | High | Medium | `.bat` kept; `scripts/launch_sentinel_console.sh` and `python -m sentinel.launch` added | Mitigated |
| R-05 | joblib model load is pickle-based | 6B.10 / 6C | Medium | High | Load only trusted local artifacts; never untrusted uploads | Open |
| R-06 | Synthetic metrics can be overclaimed as real-world AML performance | 6D | Medium | High | Fact sheet and README limitations | Open |
| R-07 | Uncommitted review log vs committed 6A.5 code | 6B.01 | Known | Low | Record working tree; do not treat dirty tree as the audited commit without noting it | Open |
| R-08 | Alerted-value KPI sums all alerts, not open-only | 6B.03 | Known | Medium | Deferred at the 6B.1 gate; not accepted as a code change | Open |
| R-09 | No Streamlit AppTest; widget behavior is source + live inspection | 6B.08 | Known | Medium | Keep pytest locks; optional AppTest later | Open |
| R-10 | Coursera wording may expect 2,000 confirmed-fraud rows; Sentinel stores 1,750 confirmed + 250 suspected | 6E | Known | Medium | Disclose; do not relabel | Open |
| R-11 | Demonstration copies in the temp directory were readable by other local users and include synthetic emails and phones | 6C.1 | Confirmed, then restricted | High (privacy of the synthetic book) | Session directory 0700 and database file 0600 | Mitigated |
