# Hosting assessment (Phase 6C)

Read on 2026-12-12. Prices and limits change. This is a recommendation, not a provisioned host. Do not deploy until that is explicitly authorized.

The public demo needs one prebuilt snapshot: `data/processed/sentinel.db` plus `reports/model/metrics.json` and `reports/model/queue.json`. Those paths are gitignored. The console refuses to generate or train when they are missing. A host that only clones the Git repository will not have a book.

## Options

| Option | Cost basis | What it does not do |
|---|---|---|
| Streamlit Community Cloud | $0 for the standard Community Cloud plan | Does not give this repository a book. Apps deploy from GitHub. The documented resource limits, as of February 2024 and still stated on the manage-app page, are about 2 CPU cores, 2.7 GB memory, and 50 GB storage. Apps without traffic for 12 hours hibernate. Apps are hosted in the United States. GitHub updates are rate-limited to five per minute. |
| Render web service, 1 CPU / 2 GB, plus a 1 GB persistent disk | $25/month for that compute plan, plus $0.25 per GB-month for the disk, as listed on the pricing page on 2026-12-12 | Free web services cannot attach a persistent disk and spin down after inactivity. A disk can be used by only one instance, so this shape cannot scale horizontally. The $7/month 512 MB plan is a tight memory budget for Streamlit plus the book and has no disk. |

Sources:

- [Streamlit Community Cloud resource limits](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app)
- [Streamlit Community Cloud status and limitations](https://docs.streamlit.io/deploy/streamlit-community-cloud/status)
- [Render pricing](https://render.com/pricing)
- [Render persistent disks](https://render.com/docs/disks)

## Recommendation

When deployment is authorized, use one Render web service on the 1 CPU / 2 GB plan with a 1 GB persistent disk mounted over the snapshot directory. Put the prebuilt book and `reports/model` on that disk once. Start the process with `SENTINEL_DEMO=1`. Session copies live in the process temp directory and can disappear on restart; the shared snapshot must stay on the disk.

Do not use Community Cloud as the first public host. It would boot from Git without the gitignored snapshot, and this application will not train a replacement.

Do not provision either host in Phase 6C.
