---
name: au-local-government-areas
description: "Look up Australian local government areas (LGAs) at coordinates, intersecting a map box or by name or code. Returns ABS 2026 statistical boundaries, state, LGA codes and areas in square kilometres. Excludes street geocoding, council contacts and legal boundaries."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Australian Bureau of Statistics"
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
  thecolab.source_url: "https://geo.abs.gov.au/arcgis/rest/services/ASGS2026/LGA/MapServer/0"
  thecolab.allowed_domains: "geo.abs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian local government areas

Look up the ABS **2026 statistical geography** from this folder. These mesh
block approximations may differ from legal boundaries. They cannot establish
council jurisdiction or property obligations. Keep unincorporated areas and
all matches on shared boundaries as returned.

```bash
python3 scripts/cli.py --point 151.215,-33.857
python3 scripts/cli.py --bbox 144.96,-37.83,144.99,-37.81 --json
python3 scripts/cli.py --search Melbourne
python3 scripts/cli.py --search 17200 --format geojson
```

- Supply WGS84 decimal degrees as longitude,latitude or
  `--bbox minLon,minLat,maxLon,maxLat`. The ABS server tests polygon
  intersection with the supplied point or envelope. Coordinates go to ABS.
- Search a case-insensitive substring of the LGA name or an exact five-digit
  code. Only mapped areas with a positive Albers area are included.
- Area is the full LGA area in square kilometres, even for a small box.
  GeoJSON implies machine output and returns full WGS84 polygons for up to
  five matches. For larger sets, get the codes and query one at a time.
- The CLI checks a separate match count. No match or incomplete results
  give errors. See `references/source-notes.md` for coverage and limits.

Source: Australian Bureau of Statistics,
[ASGS 2026 LGA](https://geo.abs.gov.au/arcgis/rest/services/ASGS2026/LGA/MapServer/0),
© Commonwealth of Australia. [ABS copyright and exceptions](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit ABS and
indicate the selection and field renaming.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live point.
