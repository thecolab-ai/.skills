---
name: nz-comcom-telecom-registers
description: "Checks whether a company is on the Commerce Commission's register of Chorus non-retail users (broadband and telecommunications wholesale customers), when it was added and whether it is limited to certain services. Also the register of eligible persons who can vote on telecommunications access codes, with removed and renamed companies. Use for 'is this ISP on the Chorus register'. Not for whether a provider is licensed, trustworthy or still trading, its plans, coverage, or company ownership."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Commerce Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.comcom.govt.nz/regulated-industries/telecommunications/register-of-chorus-non-retail-users/"
  thecolab.allowed_domains: "www.comcom.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Commerce Commission telecommunications registers

Reads two registers that the Commission publishes as PDFs, and the list of pending applications.

```bash
# Register of Chorus' non-retail users
python3 scripts/cli.py chorus --name "Enable"
python3 scripts/cli.py chorus --restricted --json
python3 scripts/cli.py chorus --since 2026-01-01
# Applications to join it
python3 scripts/cli.py applications
# Register of eligible persons for telecommunications access codes
python3 scripts/cli.py access-codes --name "Vodafone"
python3 scripts/cli.py access-codes --status removed
```

Every command takes `--json`. `--status` is `maintained`, `removed`, `renamed`, `blank` or `other`.
`--name` also searches earlier names that the registers mention.

## What the registers mean

- **Chorus' non-retail users**: those Chorus may supply telecommunications services to under
  section 69O of the Telecommunications Act 2001. `restricted: true` means a footnote limits
  the user to certain services, usually co-location. Quote the footnote.
  A missing footnote can leave the restriction unknown (`null`). Check the original PDF.
- **Eligible persons**: those who may be able to vote on some draft access codes. It is not a
  list of licensed or current providers.
- Not being listed proves nothing about whether a provider is genuine. Neither register shows
  what a company buys, sells or whether it still trades.

## Reading the answer

- `date` is when the entry was added or registered, not when it was last checked.
- Say `status` as published. A blank status is not explained: do not call it current or removed.
- `meta.register_dates` has the date in the register's heading, the date in its file name and
  the newest entry. For the eligible persons register they disagree. Give the one you rely on.
- An empty `results` with `partial: false` means no entry matched. Try one word, or an older name.
- If `meta.partial` is true, say what `skipped_reasons` lists.

Exit codes: 2 bad choice, 4 blocked, 5 network failure, 6 changed page or PDF.

For company details use `companies-office-nz`. For broadband coverage and provider statistics
use `comcom-connectivity-map`.

Reuse: Commerce Commission material is [CC BY 4.0](https://www.comcom.govt.nz/using-our-website/copyright/)
unless marked as a third party's. Attribute the Commission.

Page structure and checks: `references/source-notes.md`.
