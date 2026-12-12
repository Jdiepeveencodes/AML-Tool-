# Guided portfolio demonstration

About five minutes. Local testing only. Do not present this as a live bank, and do not file a SAR or restrict an account.

## Before you start

The prebuilt book, `reports/model/metrics.json`, and `reports/model/queue.json` must already exist. This script does not generate or train.

```text
scripts/launch_sentinel_local.sh
```

Open `http://127.0.0.1:8502`. The page should say Demonstration mode and Private session. A fresh session shows:

| Figure | Value |
|---|---|
| Transactions monitored | 100,000 |
| Open alerts | 93 |
| Open investigations | 0 |
| Alerted value | $32,175.00 |
| Queue model | random forest |
| Queue stage | after augmentation |
| Validation threshold | 0.4394 |

If a figure differs, stop. Do not talk past the screen.

## Path

1. **Executive overview.** Say that daily activity is transaction counts, and that confirmed fraud is not on this page.
2. **Alert queue.** Show the reason-code chart. Geographic inconsistency appears under observable evidence (39 alerts) and not under model contribution.
3. **Open alert 74.** Amount $192.00, wire out, evidence points 80, account `****0135`. Choose Open investigation. The workspace should name the new case and keep emails and phones off the page.
4. **Evidence.** Observable evidence for alert 74 includes geographic inconsistency. Model contribution does not.
5. **Notes.** Add one short note if you want to show the empty state filling. Say that the note does not file a SAR.
6. **Model performance.** The selected row is random forest after augmentation, validation F1 0.94, threshold 0.4394. Scores are uncalibrated. The test fold did not choose the threshold.
7. Stop. Fraud analytics is simulator ground truth for a portfolio reader. It is not investigator evidence.

A second browser should still show 0 investigations. The shared book stays at 0 cases. A full reload of the first browser starts a new private copy, so the case will not be there after a refresh.

Click-level detail is also in `docs/demo_walkthrough.md`.
