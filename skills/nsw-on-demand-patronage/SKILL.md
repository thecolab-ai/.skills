---
name: nsw-on-demand-patronage
description: "Look up monthly successful On Demand public transport trips in New South Wales, Australia by contract code, operator or service name. Excludes cancelled bookings, no-shows and rejected bookings. No schedules or performance rankings."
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
  thecolab.source_url: "https://opendata.transport.nsw.gov.au/data/dataset/f34892ca-3aa6-4536-94a7-f573e9ba4905/resource/8e9b4e2e-8427-4bfb-8852-2e31332ee28f/download/on-demand_patronage_statistics.csv"
  thecolab.allowed_domains: "opendata.transport.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW On Demand patronage

Run from the skill folder with Python 3.10+, time zone data and the repository library.

```bash
python3 scripts/cli.py --name Moree
python3 scripts/cli.py --contract R12 --json
python3 scripts/cli.py --contract P10 --history --json
python3 scripts/cli.py --contract P10 --month 2020-01 --json
```

- Default to the latest month in the whole file. Omit filters for every
  published contract that month. Match an exact code or any part of either
  operator and contract label, ignoring case, accents, apostrophes and punctuation. An ampersand also matches “and”. Filters combine.
- Use `--history` instead of `--month` for all published months, earliest
  first. Each row has its own month, `meta.month` is null and `total`
  covers all months before filtering. Keep gaps in the series.
- Report successful passenger trips by code, both available names, NSW
  reporting month (Sydney calendar, AEST/AEDT), source, CSV and name
  mapping dates, and UTC retrieval time. Names have no effective dates.
  Leave the actual operator for that month unconfirmed.
- `total` counts published rows for that month before filtering. The files
  have no paging. A missing row means unknown, even within a series.
  Only report zero when explicitly published. No statewide total.
- `latest_data` is the latest reporting month. Flag possibly stale releases
  more than two months behind. Figures can lag and be revised. They exclude
  cancellations, no-shows and rejected bookings. Service hours and capacities
  vary, so avoid performance rankings.

Credit [Transport for NSW](https://opendata.transport.nsw.gov.au/data/dataset/on-demand-patronage).
The [open data licence](https://opendata.transport.nsw.gov.au/datalicence)
is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI and
trimmed fixtures join, select and reformat the data. See [source notes](references/source-notes.md).

Quote any partial result warning with the skipped mapping rows and CSV lines.
Unreadable counts remain null. Warnings name the affected contract and month across the CSV, including outside the selected month.

Transport for NSW robots.txt excludes /search/ and /search? and permits the direct dataset requests used here.
