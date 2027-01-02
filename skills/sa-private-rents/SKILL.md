---
name: sa-private-rents
description: "Find median weekly rent and bond counts for a South Australian suburb or postcode, by dwelling type and bedrooms. The latest published quarter can lag. Excludes asking rents, addresses and individual bonds."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "South Australian Housing Trust"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.sa.gov.au/data/dataset/private-rent-report"
  thecolab.allowed_domains: "data.sa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# South Australian private rents

Look up one exact suburb (case insensitive) or postcode in the newest
[Private Rent Report](https://data.sa.gov.au/data/dataset/private-rent-report).
Run from this skill directory.

```bash
python3 scripts/cli.py Norwood --json
python3 scripts/cli.py 5118 --json
```

Report the quarter ending `meta.latest_data` first. The Housing Trust publishes
historical bonds lodged during that quarter, excluding cancelled and unlodged
bonds. When `stale` is true, explicitly flag the delay. Never present these as
current asking rents. Cite the workbook URL and UTC retrieval time.

Keep every matching Metro and Country row separate, even for one postcode.
`meta.total` counts all locality rows in the selected sheet and `returned`
counts matches. Each row has figures by dwelling type and bedrooms plus the
source totals. Medians are AUD per week. The report masks small counts
(1–5 dwellings) with `*` and rounds flat and house totals to the nearest five.
Preserve published numbers and the mask. Null means blank or unknown.
Do not add rows, infer hidden counts or combine medians.

Credit South Australian Housing Trust, Private Rent Report, DATA SA,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The skill filters
and reformats the published tables. See [source notes](references/source-notes.md).
