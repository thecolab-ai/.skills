---
name: invercargill-civic-theatre
description: "Look up performances by title, summary, category or date at the Civic Theatre in Invercargill, New Zealand. Includes local start and listed end times. Council listings only. No ticket prices, availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "southland"
  thecolab.place: "invercargill"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Invercargill City Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.icc.govt.nz/community/community-facilities/civic-theatre/02-whats-on-at-the-civic"
  thecolab.allowed_domains: "www.icc.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Invercargill Civic Theatre

Read [What’s on at the Civic](https://www.icc.govt.nz/community/community-facilities/civic-theatre/02-whats-on-at-the-civic)
from this directory. The site refuses some cloud servers with HTTP 405.
Run from a home connection. Leave at least seven seconds between requests
per [robots.txt](https://www.icc.govt.nz/robots.txt).

```bash
python3 scripts/cli.py --category music
python3 scripts/cli.py --keyword cycling --json
python3 scripts/cli.py --date 2027-03-30 --json
```

With no filters, list all posted performances. Combine `--find` (title
substring), `--keyword` (title or council summary substring), `--category`
(whole category) and `--date` (local start date). Text filters ignore case,
macrons and quotes and treat dashes as spaces. All commands support
`--json`. Keep the council and show links, UTC retrieval time, listing count
and source date and time together. Times are local to Pacific/Auckland.
A null end time means none is shown. The council gives no page update date.

Report listings only. Other sessions, changes, cancellation status and
ticket availability are unknown. No purchases or bookings. A full first
page or changed paging controls fail closed.

[Council terms](https://www.icc.govt.nz/terms-conditions) allow copying,
printing or downloading council documents. Images have separate restrictions
and are excluded. Credit Invercargill City Council and retain its copyright.
See [source notes](references/source-notes.md) for coverage and errors.

Keep warnings about skipped listings with the results. Only readable
performances count towards totals. A verified empty calendar exits 0.
Unverified calendars and searches that may match only skipped listings exit 6.
