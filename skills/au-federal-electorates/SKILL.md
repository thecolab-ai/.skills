---
name: au-federal-electorates
description: "Find Australian federal electorates intersecting a WGS84 point or bounding box in the March 2025 AEC boundary edition. Returns names and areas in square kilometres, with optional GeoJSON. Excludes later redistributions, enrolment and polling places."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Australian Electoral Commission via Digital Atlas of Australia"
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
  thecolab.source_url: "https://services-ap1.arcgis.com/ypkPEy1AmwPKGNNv/arcgis/rest/services/Federal_Electoral_Boundaries_2025/FeatureServer/0"
  thecolab.allowed_domains: "services-ap1.arcgis.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---


# Australian federal electoral divisions, March 2025

Use the [Digital Atlas of Australia boundary layer](https://www.arcgis.com/home/item.html?id=6b76debb96fa456a8d237a09de680e9e)
for the **March 2025 edition** only. Later redistributions are excluded.
Do not infer present enrolment, current representation or where to vote.
For House results at the 2025 election see au-federal-election.

```bash
python3 skills/au-federal-electorates/scripts/cli.py find --point 149.127 -35.308 --json
python3 skills/au-federal-electorates/scripts/cli.py find --bbox 151.18,-33.88,151.25,-33.84
python3 skills/au-federal-electorates/scripts/cli.py find --point 151.2153 -33.8568 --format geojson
```

Supply one WGS84 point (longitude then latitude in decimal degrees)
or a box (`minLon,minLat,maxLon,maxLat`). Coordinates are sent to the
public ArcGIS service. It tests intersection upstream. Keep all matches,
including divisions touching a boundary. No intersection returns exit 2.
Use a smaller box if a response exceeds the download limit.

`--json` returns `meta` and `results` via `scripts/provenance.py`.
`--format geojson` returns a WGS84 FeatureCollection with the same
`meta` and full division polygons, for up to three matches. A box does
not clip the polygons. `area_sqkm` always covers the entire division.

Give the March 2025 edition (`latest_data`), UTC retrieval time, source,
total, all matching names and warnings. `paging_complete` is checked
against the upstream count. No key required. See [source notes](references/source-notes.md).
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.

[Item terms](https://www.arcgis.com/sharing/rest/content/items/6b76debb96fa456a8d237a09de680e9e?f=json)
permit commercial reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit © Commonwealth of Australia (Australian Electoral Commission) 2025.
Fields are selected and renamed. Geometry is requested in WGS84.
