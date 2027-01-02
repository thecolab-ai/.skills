---
name: wellington-mobility-parking
description: "Find Wellington City, New Zealand mobility parking by street or map area. Read mapped bay counts, meter flags and all recorded time restrictions including other times. No live vacancies, fees or permission decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.place: "wellington"
  thecolab.category: "transport"
  thecolab.source_owner: "Wellington City Council"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://gis.wcc.govt.nz/arcgis/rest/services/Transportation/Parking_Spaces/MapServer/4"
  thecolab.allowed_domains: "gis.wcc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Wellington Mobility Parking

Run from this skill directory. Each call checks the full public point inventory
against the council's object IDs, then filters locally.

```bash
python3 scripts/cli.py --street cuba
python3 scripts/cli.py --street "Thorndon Quay" --json
python3 scripts/cli.py --bbox 174.774,-41.296,174.776,-41.293 --format geojson
```

- Use a case-insensitive part of the street name. WCC uses abbreviations like
  ST and PDE. An unknown street raises an error. A valid box can match no points.
  Coordinates are WGS84 decimal degrees, west,south,east,north inclusive.
- Omit filters for the full layer. JSON includes location and space totals.
  GeoJSON returns the same metadata and point features. One point may cover
  multiple spaces. The totals describe mapped capacity only.
- Report all populated restriction slots, school term and meter fields, notes and
  any count mismatch together. Times use Pacific/Auckland (NZST/NZDT).
  Null means unknown. Keep overlapping or conflicting entries as supplied.
  Never infer current parking rights, price or availability.
- `installed_utc` is the recorded installation time where supplied. The layer
  publishes no dataset update date, so freshness is unknown. Retrieval is UTC.
  No live occupancy or coverage of every accessible space is implied.
- Attribute [Wellington City Council](https://data-wcc.opendata.arcgis.com/).
  Council online GIS data is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  The CLI filters and restructures fields. See [source notes](references/source-notes.md)
  for map links, coverage and failure handling.
