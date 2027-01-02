---
name: act-hospital-activity
description: "Look up ACT public hospital activity in Canberra, Australia by month and hospital. Includes same-day and overnight hospitalisations, patient days, average stay, births and caesarean sections. Excludes live bed availability, forecasts and advice."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "health"
  thecolab.source_owner: "ACT Government"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.data.act.gov.au/d/crxv-vjeh"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT public hospital activity

Use the [activity](https://www.data.act.gov.au/d/crxv-vjeh) and
[performance](https://www.data.act.gov.au/d/6bf8-craa) tables for historical
admitted patient care in Australian Capital Territory public hospitals.

```bash
python3 scripts/cli.py --location act
python3 scripts/cli.py --month 2026-02 --location university --json
python3 scripts/cli.py --month 2023-07 --json
```

- Omit location for all three hospitals and the ACT total. Choose `canberra`
  for Canberra Hospital, `north` for North Canberra Hospital, `university`
  for University of Canberra Hospital or `act` for the published total.
  The university hospital has no maternity series in these tables.
- Default to the newest month in either table. Cite the reporting month
  (Canberra local time, Australia/Sydney), both sources, their latest months,
  portal update timestamps and retrieval time in UTC. Flag a stale series
  when its latest month trails the current month by more than three months.
- Report monthly and July-based financial year to date figures separately.
  Keep `<5` as printed. Never reconstruct suppressed counts. Distinguish
  hospitalisations from patient days and average overnight stay in days.
  The tables report totals alongside subgroups. Do not add them together.
- Report skipped rows and missing series as unknown when partial.
  See [source notes](references/source-notes.md) for units and coverage.

Credit Australian Capital Territory for the filtered and reformatted data.
The [ACT copyright statement](https://www.act.gov.au/copyright) generally
licenses website content under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
with exceptions including third-party material. Neither table specifies its own licence.

The ACT data portal’s robots.txt asks for one second between requests.
