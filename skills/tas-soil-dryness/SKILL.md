---
name: tas-soil-dryness
description: "Tasmania, Australia rain to 9am, Soil Dryness Index (SDI) in millimetres and Forest Drought Factor (DF) at weather stations in the daily Tasmania Fire Service table. Personal non-commercial use only. No fire danger forecast, ban, drought declaration or safety advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "environment"
  thecolab.source_owner: "Tasmania Fire Service"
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
  thecolab.source_url: "https://www.fire.tas.gov.au/fire-danger-rating/drought-sdi-table/"
  thecolab.allowed_domains: "www.fire.tas.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---


# Tasmania daily soil dryness

Read the [TFS observations table](https://www.fire.tas.gov.au/fire-danger-rating/drought-sdi-table/)
for personal non-commercial use. This lists rainfall and fire weather observations.
It excludes forecasts, official fire danger ratings, drought declarations and advice.

```bash
python3 scripts/cli.py --station Hobart
python3 scripts/cli.py --station Launceston --json
```

- Omit the station filter for the whole table. The filter finds a substring
  of the published label, ignoring case. Labels can be shortened or repeated.
  Keep all matching rows separate. Where ambiguous_label is true, the table
  cannot establish a unique station identity. The row number is for this edition only.
- Report rain to 9am and Soil Dryness Index in millimetres. Forest Drought
  Factor is unitless. Include the label, observation date, source URL, credit
  and UTC retrieval time. The bulletin says 9am. The skill assumes Hobart
  local time (AEST or AEDT).
- TFS expects an update around 10am daily. Before noon yesterday's table
  may still be returned. Always flag previous_day results. Future, older,
  malformed or incomplete tables and unknown names fail.
- Totals count station rows on one page. No pagination or unique station
  count is implied. See [source notes](references/source-notes.md).

© Tasmania Fire Service. Issued by the Bureau of Meteorology, Hobart.
The [TFS terms](https://www.fire.tas.gov.au/Show?pageId=colCopyright)
allow personal non-commercial viewing and copying for yourself. The legacy
terms page may be unavailable. No redistribution. The fixture is synthetic.

The Tasmania Fire Service robots.txt excludes /search/, outside this lookup.
