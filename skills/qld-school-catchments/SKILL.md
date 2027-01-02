---
name: qld-school-catchments
description: "Look up mapped Queensland state school catchments in Australia at a point or in a small area. Returns primary, junior secondary or senior secondary names, codes and data dates. No address conversion or enrolment guarantee."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "education"
  thecolab.source_owner: "State of Queensland (Department of Education)"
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
  thecolab.source_url: "https://spatial-gis.information.qld.gov.au/arcgis/rest/services/Society/SchoolsAndSchoolCatchments/MapServer"
  thecolab.allowed_domains: "spatial-gis.information.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland state school catchments

Look up one state school level. The [department's catalogue](https://www.data.qld.gov.au/dataset/queensland-state-schools-geographic-information)
defines `primary` as Prep to Year 6, `junior` as Years 7–10 and `senior` as
Years 11–12. The map service receives the coordinates. Use a public place
or a location the user intends to share. No address lookup is included.

Run from the skill folder. Supply WGS84 decimal degrees, longitude first.

```bash
python3 scripts/cli.py primary --point 153.0251 -27.4698 --json
python3 scripts/cli.py junior --bbox 153.024,-27.470,153.026,-27.469 --format geojson
```

The [map service](https://spatial-gis.information.qld.gov.au/arcgis/rest/services/Society/SchoolsAndSchoolCatchments/MapServer)
checks intersections upstream, including boundaries. A box takes west,
south, east and north. GeoJSON returns whole polygons. A search over 50
polygons fails. A missing match leaves coverage unknown.

Keep all matches with centre name and code, including leading zeros.
`meta.total` counts matching polygons. Quote the layer URL, UTC retrieval
time and `latest_data` from the source currency date (Queensland calendar,
AEST UTC+10). Flag prior-year results. No future-year selection is available.
The department has not independently verified positional accuracy. A mapped
intersection cannot confirm admission or eligibility.

Credit State of Queensland (Department of Education), Queensland state
schools geographic information, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Results are spatially filtered and reformatted. See [source notes](references/source-notes.md).
