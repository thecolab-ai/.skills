---
name: nsw-trainlink-patronage
description: "Look up estimated monthly trips on a regional NSW TrainLink train or coach in Australia by service number or route description. Preserves reported ranges. No live loading, schedules or bookings."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "Transport for NSW"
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
  thecolab.source_url: "https://opendata.transport.nsw.gov.au/data/api/3/action/package_show?id=nsw-trainlink-regional-train-and-coaches-statistics"
  thecolab.allowed_domains: "opendata.transport.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW TrainLink regional passenger journeys

Run from the skill folder with Python 3.10+ and Sydney zone data.

```bash
python3 scripts/cli.py --service ST21
python3 scripts/cli.py --text "Armidale To Tenterfield" --month 2026-11 --json
python3 scripts/cli.py --service 330 --month 2026-11 --json
```

- Use an exact service code or a description fragment, ignoring case.
  Preserve the direction and any day or night label. A description search
  misses services without descriptions. Counts include all service rows
  in this workbook, even when the month is blank.
- Use `--month YYYY-MM` for one reporting month (Sydney calendar, AEST
  or AEDT). The default is the latest month with any reported service
  figures. Coverage starts July 2021. No older files, passenger type
  breakdown or statewide totals.
- Give the **estimated monthly passenger trips**, service code, mode,
  description, month, workbook URL, Passenger Journeys cell, file date
  and UTC retrieval time. Keep `0-10` as printed in `trip_label`.
  A null label means unknown. Both cases have null `estimated_trips`.
  Report freshness warnings. Refunds and alterations can change the
  figures after travel. A listed code cannot confirm service operation.

Credit [Transport for NSW](https://opendata.transport.nsw.gov.au/data/dataset/nsw-trainlink-regional-train-and-coaches-statistics).
The [open data licence](https://opendata.transport.nsw.gov.au/datalicence)
is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI and
trimmed fixture select and reformat spreadsheet values. See [source notes](references/source-notes.md).
