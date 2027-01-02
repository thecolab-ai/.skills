---
name: queenstown-parking-meters
description: "Look up Queenstown parking meter locations, hourly tariffs, operating hours, maximum stays and public holiday flags in New Zealand by road, car park or map box. Council inventory only. No live spaces or parking permission decision."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago"
  thecolab.place: "queenstown"
  thecolab.category: "transport"
  thecolab.source_owner: "Queenstown Lakes District Council"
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
  thecolab.source_url: "https://services1.arcgis.com/9YyqaQtDdDR8tupG/arcgis/rest/services/AWM_Parking_Meters/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queenstown parking meters

Run from the skill folder with Python 3.10+ and the repository library.

```bash
python3 scripts/cli.py --query Boundary
python3 scripts/cli.py --query Brecon --format json
python3 scripts/cli.py --bbox 168.661,-45.034,168.662,-45.032 --format geojson
```

Search road and car park names by case-insensitive substring. Combine
with an inclusive WGS84 box (west,south,east,north) or omit both filters
for all meters marked In Use. Use `--json` or `--format json` for rows.
GeoJSON points are meter locations in longitude, latitude order.

Report the road, car park, on/off-street type, tariff in NZD per hour,
days, hours (Pacific/Auckland), maximum stay in both source units and
public holiday flag. Keep the two maximum stay values as listed even
when hours are rounded. Identical opening and closing times leave the
operating period unknown. No occupancy, parking permission or fee totals.

Include the [council source](https://www.arcgis.com/home/item.html?id=e84d7aafdeda4581aeb5fcb00a70ca6d),
layer edit and UTC retrieval time. The daily export has no confirmed
sync time or effective date. `In Use` is an inventory label. Current
meter functionality and current restrictions remain unknown.

Contains data sourced from Queenstown Lakes District Council, licensed
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The CLI selects fields, filters rows, converts edit times and reformats
points. See [source notes](references/source-notes.md).
