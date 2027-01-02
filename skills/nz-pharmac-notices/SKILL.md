---
name: nz-pharmac-notices
description: "Look up New Zealand Pharmac consultations, decisions, requests for proposals and tender notices by keyword, subject or notice type. Returns publication and update dates, closing labels and links, one page at a time. Excludes funding eligibility and medical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Pharmac"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.pharmac.govt.nz/news-and-resources/consultations-and-decisions"
  thecolab.allowed_domains: "www.pharmac.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Pharmac consultations and decisions

Run from the skill folder. No authentication required.

```bash
python3 scripts/cli.py --type decision --keyword prasugrel --json
python3 scripts/cli.py --type consultation --json
python3 scripts/cli.py --type rfp --page 2 --json
python3 scripts/cli.py --type tender --json
python3 scripts/cli.py --subject "Hospital devices" --type rfp --json
```

Read one [index](https://www.pharmac.govt.nz/news-and-resources/consultations-and-decisions)
page per call. Omit type to include all four types. Optionally filter by
subject (Medicines, Hospital devices, COVID-19). Pharmac's keyword search
can match individual words and notice bodies. It is not a phrase search.
By default the CLI sends the keyword as typed, trimming outer spaces.
Add `--fold-keyword` to fold case, remove macrons and quotes (including
apostrophes) and treat dashes as spaces. This can change totals and
which notices appear on each page. Keep the same setting across pages.
Use the returned source URL to check the exact query.
A confirmed zero gives an empty result. A page
outside the reported range gives an error. Pages start at 1. Follow
through to the reported last page if needed. Avoid combining pages if the
total changes or IDs repeat. Each call returns at most 25 notices and
reports the total across all matches. Only a single page with no skipped notices is complete.

Report partial pages with the skipped count and affected notices. Never
treat a partial page as exhaustive. Return title, type, link, subjects
(empty when unlisted), abstract if supplied, publication and update
dates, and closing label. Null means no closing label. Quote labels
exactly. Never infer a year or open status. Read the notice for deadlines,
terms and corrections, which may postdate the displayed update.
Dates are NZ calendar dates. JSON latest_data is the newest publication
on the requested page. Retrieval is UTC. These announcements cannot
establish present funding, eligibility or clinical advice.

Credit and link to Pharmac as creator and owner. Index data extracted
and dates reformatted from pharmac.govt.nz. Pharmac does not endorse this
use. [Pharmac copyright](https://www.pharmac.govt.nz/about-this-site/copyright)
applies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless
stated otherwise. Indicate changes. Logos, emblems, trademarks, photos,
images and third-party material are excluded. MIT covers code.
See [source notes](references/source-notes.md).
