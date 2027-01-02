---
name: vic-station-entries
description: "Find historical annual station entries for Victorian rail stations in Australia, including V/Line and Melbourne metro, with published metropolitan day-type and time-band averages. No live crowding or total network trips."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "transport"
  thecolab.source_owner: "Department of Transport and Planning, Victoria"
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
  thecolab.source_url: "https://opendata.transport.vic.gov.au/dataset/annual-metropolitan-train-station-patronage-station-entries"
  thecolab.allowed_domains: "opendata.transport.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victoria train station entries

Run from the skill folder with Python 3.10+, time zone data and the repository library.

```bash
python3 scripts/cli.py metro "Southern Cross" --format json
python3 scripts/cli.py regional "Southern Cross"
python3 scripts/cli.py regional Geelong --year 2023-2024 --bbox 144,-39,145,-38 --format geojson
```

- Choose `metro` or `regional`. Search by station name fragment or exact
  Stop_ID. Omit the query to list all stations in the selected network.
  Names can vary by year. The optional WGS84 bounding box uses local
  point containment with inclusive edges, west,south,east,north.
  GeoJSON uses longitude then latitude.
- Report the network, station, financial year (July to June), units,
  retrieval time and source. Default is the latest published historical
  period. There can be a substantial publication lag. Local times are
  Australia/Melbourne (AEST or AEDT).
- Annual entries are estimates rounded to the nearest 50. Values below
  50 are rounded up to 50. Precision varies by station. Outside myki,
  conductor counts may be affected by crowding. Station entries cannot
  measure total network trips or live crowding.
- **Southern Cross** regional figures cover gates to platforms 1–8.
  Metro figures exclude those gates. Entries for regional services at
  other metropolitan stations count towards metro. Within-station
  transfers are excluded from metro entries.
- Only metro publishes daily averages. Use `meta.definitions` for the
  selected year's day types and normal weekday time bands. Some older
  resources lack definitions. Leave exact hours unknown in that case.
  A regional null means no breakdown published. Do not add overlapping
  averages or treat missing data as zero.

Credit Victoria's Department of Transport and Planning. The
[metropolitan](https://opendata.transport.vic.gov.au/dataset/annual-metropolitan-train-station-patronage-station-entries)
and [regional](https://opendata.transport.vic.gov.au/dataset/annual-regional-train-station-patronage-station-entries)
datasets and trimmed fixtures are used under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI selects
and reformats records. See [source notes](references/source-notes.md).

The open data portal’s robots.txt excludes search and filter queries such as ?q= and ?tags=. These lookups use dataset and resource URLs.
