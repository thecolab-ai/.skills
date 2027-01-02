---
name: nsw-bush-fire-prone-land
description: "Look up mapped bush fire prone land categories and update dates in New South Wales, Australia, by coordinates or a small box. Planning map only. No current fire danger, safety assessment or property certification."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "NSW Rural Fire Service"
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
  thecolab.source_url: "https://mapprod3.environment.nsw.gov.au/arcgis/rest/services/ePlanning/Planning_Portal_Hazard/MapServer/229"
  thecolab.allowed_domains: "mapprod3.environment.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW bush fire prone land

Look up vegetation categories and buffers in the NSW Planning Portal.
Use only for planning map information. The map cannot establish property
status, current fire danger or safety. No address or parcel search is included.
The service receives the coordinates. Use a public place or a location
the user intends to share.

Run from this skill folder with longitude first, WGS84 decimal degrees.

```bash
python3 scripts/cli.py --point 150.312 -33.733 --json
python3 scripts/cli.py --bbox 151.22061,-33.81767,151.22064,-33.81763 --format geojson
```

The [planning layer](https://mapprod3.environment.nsw.gov.au/arcgis/rest/services/ePlanning/Planning_Portal_Hazard/MapServer/229)
checks intersections upstream, including boundaries. A box takes west,
south, east and north. GeoJSON returns full polygons. Queries exceeding
50 matches or 8 MB per response fail. Even one polygon can exceed that
size. Use plain JSON for attributes alone.

Report every `d_Category` with its `updated_utc`, the layer URL and UTC
retrieval time. Keep vegetation buffers distinct from categories 1–3.
`meta.legend_rgba` gives the layer's map colours by label when available.
If `meta.partial` is true, report `skipped_count` and the polygon IDs in
`skipped`. Dates and categories then cover only the verified polygons.
`meta.total` counts polygons. `meta.latest_data` is the newest matching
update, not a certification date. Highlight stale results (any update over
365 days old). Current coverage is unknown. A missing match gives no
evidence that a property is clear.

Credit NSW Rural Fire Service and contributing councils, [NSW Bush Fire
Prone Land](https://data.nsw.gov.au/data/dataset/nsw-bush-fire-prone-land),
Creative Commons Attribution (version unspecified). Data filtered and
reformatted. See [source notes](references/source-notes.md).
