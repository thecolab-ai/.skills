---
name: brisbane-community-halls
description: "Find Brisbane City Council community halls in Queensland, Australia by location or room seating capacity. Returns listed hire hours, seating and standing capacities, hearing systems and disability parking. Directory snapshot only. No prices, availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Brisbane City Council"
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
  thecolab.source_url: "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/community-halls"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane community halls

Run in this directory to read the council's annual hall directory.

```bash
python3 scripts/cli.py --search 'Acacia Ridge'
python3 scripts/cli.py --seats 180 --stage --json
python3 scripts/cli.py --disability-parking --bbox 152.91,-27.56,152.92,-27.55 --format geojson
```

- Combine filters or omit them for all halls. Search ignores case
  and repeated spaces and matches part of a name, suburb or address.
  Initials such as C.J. also match C J or CJ.
  Map boxes use west,south,east,north in WGS84 decimal degrees.
- `--seats` requires one room with at least that many seats. Read the
  full room descriptions for standing limits and alternative layouts.
  At Centenary, read the tables, AV, kitchen and air conditioning fields
  for Hall 2 and the three meeting rooms. Include stage access, parking
  notes and any party restrictions in the summary when relevant.
  Never add the rooms together. Stage and on-site disability parking
  filters require Yes at venue level. They do not describe a specific room.
- Include the source URL, update and due dates and retrieval time (UTC).
  The council reported an October 2026 update with a February 2026 due
  date and inconsistent coverage dates. Flag possible staleness.
  Hire hours are Brisbane AEST (UTC+10 year round). Current availability,
  specific access needs, fees and temporary changes remain unknown.

[Community halls](https://data.brisbane.qld.gov.au/explore/dataset/community-halls/),
© Brisbane City Council 2026, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the council. Fields selected and reformatted, largest listed seating
capacity extracted per venue. robots.txt disallows automated access to this path; check that your use is allowed.
See `references/source-notes.md`.

A verified empty listing exits 0. No halls listed. Check availability with council.
