---
name: au-worker-fatalities
description: "Look up Australian worker deaths from traumatic injuries at work and rates per 100,000 workers by state or territory for any calendar or financial year in Safe Work Australia’s latest ten-year tables. Excludes diseases, bystanders and preliminary reports."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Safe Work Australia"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.safeworkaustralia.gov.au/datasets/work-related-fatalities-data"
  thecolab.allowed_domains: "data.safeworkaustralia.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian worker fatalities

Use the [Safe Work Australia annual dataset](https://data.safeworkaustralia.gov.au/datasets/work-related-fatalities-data)
for traumatic injury deaths among workers. These are historical tables.
They exclude commuting deaths, occupational diseases and bystanders.

```bash
python3 skills/au-worker-fatalities/scripts/cli.py
python3 skills/au-worker-fatalities/scripts/cli.py --state ACT --year 2019 --json
python3 skills/au-worker-fatalities/scripts/cli.py --state QLD --year 2024
python3 skills/au-worker-fatalities/scripts/cli.py --state "Western Australia" --financial-year 2024-25 --json
```

- Select a calendar year in the latest ten-year workbook. The default
  is its final year (`meta.latest_data`). Use a state or territory name or code,
  or AU for the published total. All rows for one year fit on one page.
- Use `--financial-year YYYY-YY` instead of `--year` for Tables 7.3 and
  7.4. Keep these periods separate. Financial `year` and `latest_data` use
  the published range. Calendar `year` remains numeric.
- Give location of death, year of death, count and rate per 100,000
  workers. Rates follow the workbook's one-decimal display. A small
  count can change substantially from one year to another.
- A zero count can accompany an unpublished rate. Keep NP or any other
  marker alongside a null result. `partial` flags unavailable measures.
- Report any skipped locations. A requested location that cannot be
  matched across tables exits 6.
- Cite Tables 7.1 and 7.2 (calendar) or 7.3 and 7.4 (financial), workbook URL, publication date and retrieval
  time (UTC). The catalogue update date can differ from publication.
  Dates have no time of day. Freshness uses the Sydney calendar.

Credit **© Commonwealth of Australia**, Safe Work Australia, Traumatic
Injury Fatalities detailed data file. The dataset page permits use under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), including
commercial reuse. Identify selection, reformatting and rounding, link
the licence and avoid implying endorsement. The [copyright terms](https://www.safeworkaustralia.gov.au/copyright)
exclude logos, media, trademarks, third-party and separately licensed
material. See [source notes](references/source-notes.md).

JSON uses `scripts/provenance.py`. Run `scripts/test_contract.py` offline
and `scripts/smoke_test.py` live.
