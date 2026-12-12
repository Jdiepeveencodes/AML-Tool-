# Deployment preparation (Phase 6C)

This document prepares a public demonstration. It does not authorize provisioning, a push to `main`, or a deploy.

## What a host must already have

Build the snapshot once, on a machine you control, from the repository root:

```text
python -m sentinel.data.generate --profile baseline
python -m sentinel.ml.train --profile baseline
python -m sentinel.risk.queue --profile baseline
```

That writes the gitignored book and measured reports. Copy those files onto the host's persistent disk. Do not run those commands on every boot, and do not add them to a start script.

`python -m sentinel.launch --check` confirms the three artifacts exist and does not start training. A missing artifact exits 2 and names the gap without a machine path.

## How the console starts

Local single-user launch, shared book:

- Windows: `scripts/launch_sentinel_console.bat`
- macOS or Linux: `scripts/launch_sentinel_console.sh`
- Either platform: `python -m sentinel.launch`

Public demonstration:

```text
SENTINEL_DEMO=1 python -m sentinel.launch
```

`config/demo.env.example` records that variable. With demonstration mode on:

- The profile is the baseline book.
- Each browser session gets its own SQLite copy under the process temp directory.
- Cases, notes, and dispositions stay in that copy.
- Reset demonstration replaces the copy from the shared snapshot.
- Model metrics stay read-only in `reports/model`.
- The process never calls generation or training.

Demonstration mode is off unless `SENTINEL_DEMO` is `1`, `true`, `yes`, or `on`. Local use keeps the shared book.

## Local testing only

This is for one machine. It does not provision a host and it does not publish.

```text
scripts/launch_sentinel_local.sh
python -m sentinel.launch --local
```

`--local` binds Streamlit to `127.0.0.1:8502`, sets `SENTINEL_DEMO=1`, and does not train. Other machines cannot open that address. A browser on this machine gets a private copy of the prebuilt book. The Windows double-click launcher is unchanged.

## Dependencies

`requirements.txt` is the pinned set, including the NumPy and Faker pins that the synthetic book depends on. A host installs with:

```text
python -m pip install -r requirements.txt
python -m pip install -e .
```

Changing NumPy or Faker can change a regenerated book. Do not regenerate as part of startup. CI uses the same install, then `ruff check src tests dashboard` and `pytest`. The workflow is `.github/workflows/ci.yml`. It does not deploy.

## Clean-environment test

On 2026-12-12 a new virtual environment outside the repository installed `requirements.txt` and the editable package, then ran:

```text
ruff check src tests dashboard
All checks passed!

pytest -q
67 passed, 2 warnings in 13.36s

python -m sentinel.launch --check
Prebuilt snapshot is present. No training was started.
```

That test is not a public URL check. Phase 6C.1 later loaded the same demo through a temporary HTTPS tunnel. See the Phase 6C.1 section of `docs/development_log.md`. Render was not provisioned.

## Still blocked

- No durable host. The 6C.1 check used a temporary HTTPS tunnel. Render was not provisioned.
- The snapshot is not in Git. A clone alone cannot serve the demo.
- Session isolation held for two browsers on that temporary URL. A full reload starts a new private copy.
- Render's persistent disk cannot be shared by more than one instance.
- The nbconvert advisory from Phase 6B stays deferred. Notebook tooling is not on the start path.
