---
name: act-public-transport-stops
description: "Find Canberra bus, school bus and light rail stops in the ACT, Australia by name, ID, service type or map box. Returns dated map points and stop codes. Cannot confirm current service, boarding accessibility or departure times."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.place: "canberra"
  thecolab.category: "transport"
  thecolab.source_owner: "Australian Capital Territory"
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
  thecolab.source_url: "https://services1.arcgis.com/E5n4f1VY84i0xSjy/ArcGIS/rest/services/Transport_Canberra_Stop/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com,www.actmapi.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Canberra public transport stop map

Read the [ACTmapi Transport Canberra Stop layer](https://services1.arcgis.com/E5n4f1VY84i0xSjy/ArcGIS/rest/services/Transport_Canberra_Stop/FeatureServer/0) from this skill folder.

```bash
python3 scripts/cli.py --stop-id 4964
python3 scripts/cli.py --name "Belconnen Interchange Arrivals" --format json
python3 scripts/cli.py --kind rail --bbox 149.13,-35.19,149.14,-35.18 --format geojson
```

- Use an exact stop ID, case-insensitive name fragment or a WGS84 west,south,east,north box in decimal degrees. Filters combine. GeoJSON points use longitude then latitude. Keep stop IDs and codes as strings. Names can repeat at different points.
- `--kind` matches one exact category. Use `bus` for Bus Only, `school` for School Bus Only, `both` for Bus and School Bus and `rail` for Light Rail Only. Omit filters for the complete map. The total counts all source features before filtering. The script checks every page against the layer ID index.
- Quote the GTFS extraction timestamp and retrieval time in UTC. The snapshot can be months old. It cannot confirm present service, active stop locations, schedules or accessibility. Null wheelchair boarding labels mean unknown. No match exits 2, incomplete data exits 6.

Transport Canberra Stop from ACTmapi ©Australian Capital Territory. [Layer metadata](https://www.arcgis.com/home/item.html?id=fc508a1c51de404f9e5ea2e0e1849aae) lists [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [ACTmapi terms and disclaimer](https://www.actmapi.act.gov.au/terms-and-conditions) apply. Information only, with no warranty of accuracy, completeness or currency. Output and fixtures select and reformat records. No endorsement implied. The host refused robots.txt checks (403).

See [source notes](references/source-notes.md), `scripts/provenance.py`, `scripts/test_contract.py` and `scripts/smoke_test.py`.
