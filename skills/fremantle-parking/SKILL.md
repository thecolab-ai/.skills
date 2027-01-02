---
name: fremantle-parking
description: "Compare the City of Fremantle all-day parking table in Western Australia by car park name or ID. Read ticket machine and EasyPark prices with weekday, weekend and time-limit wording. Excludes real-time vacancies, street rates and permits."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.place: "fremantle"
  thecolab.category: "transport"
  thecolab.source_owner: "City of Fremantle"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.fremantle.wa.gov.au/services-and-support/parking-and-transport/parking-locations/"
  thecolab.allowed_domains: "www.fremantle.wa.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Fremantle all-day parking

Use Python 3.10+ and network access from this directory. Read all groups
or match a case-insensitive name fragment or exact ID. IDs such as 12A
and 12B share a row. `01` and `Car Park 01` match ID 1. A street name alone can refer to other locations.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --park 31
python3 scripts/cli.py --park Norfolk --json
```

- Cite the [City of Fremantle parking locations table](https://www.fremantle.wa.gov.au/services-and-support/parking-and-transport/parking-locations/),
  page edit timestamp, UTC retrieval time, returned and total groups.
  Preserve partial warnings. Skipped groups have unknown rates.
- `meta.map_url`, when present, links to the City’s parking location map for looking up these IDs.
- Keep ticket machine and EasyPark amounts separate in AUD. Retain
  days, time limits, area restrictions and units exactly. Perth uses
  AWST (UTC+8). Some weekend prices are hourly. The three-hour limit
  row at Fishing Boat Harbour has no explicit rate unit in the HTML.
- This reads the all-day table only. It excludes other locations, offers,
  permits, app charges, availability and opening times. Do not calculate
  a bill. The table gives no separate effective date. Link the returned
  fee schedule for full terms, other parks and payment minimums.
- The [2026–27 V1 schedule](https://www.fremantle.wa.gov.au/wp-content/uploads/2026/07/Car-Parks-Fee-Schedule-2026-2027-V1.pdf)
  lists Beach Street 12a. The HTML groups 12A and 12B. Flag the
  discrepancy for 12B. Never infer that all parks on the same street
  have these prices.

The City reserves copyright and [disclaims accuracy and completeness](https://www.fremantle.wa.gov.au/disclaimer/).
No open licence or commercial reuse grant identified. MIT covers code.
See [source notes](references/source-notes.md), `scripts/provenance.py`,
`scripts/test_contract.py` and `scripts/smoke_test.py`.
