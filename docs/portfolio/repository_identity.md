# Repository identity

Checked 2026-12-12. Nothing in this file was applied to GitHub. The repository was not renamed, the description was not changed, and no release was published.

## Current repository

| Field | Value |
|---|---|
| Account | `Jdiepeveencodes` |
| Name | `AML-Tool-` |
| URL | `https://github.com/Jdiepeveencodes/AML-Tool-` |
| Visibility | Private |
| Description on GitHub | `Bank Fraud Detection tool AML/BSA Portfolio ` |

That description is the live text, including the trailing space. It is broader than the evidence. The draft below is the replacement to apply only when publication is approved.

## Proposed name

`sentinel-financial-crime-intelligence`

Branding: SENTINEL — Financial Crime Intelligence & Investigation Platform. Tagline: Detect. Investigate. Explain.

`gh api repos/Jdiepeveencodes/sentinel-financial-crime-intelligence` returned HTTP 404. A GitHub search for that string in repository names returned `total_count` 0. The name is unused on this account. GitHub names are per account, so this check does not reserve the name.

## Draft description

Do not apply until publication is approved.

```text
Synthetic financial-crime detection and investigation console for a fictional bank. Measured models, reason codes, and a case workflow. Not a production AML system.
```

## Hygiene

Tracked tree on this branch:

- No `.db`, `.joblib`, `.pkl`, `.pem`, or `.env` files are tracked.
- No private-key blocks or common token prefixes were found in tracked Python, Markdown, YAML, or notebook text.
- Customer emails in the book use `@sentinel-community.test`. That domain appears in the data dictionary, tests, and the development log as the fictional pattern. It is not a list of customer addresses.
- Screenshots under `docs/screenshots/` are UI stills and charts. The portfolio case studies do not include names, emails, or phone numbers.

The book, fitted pipelines, and `reports/**` stay gitignored. A clone cannot serve the console until those artifacts are built or copied in.
