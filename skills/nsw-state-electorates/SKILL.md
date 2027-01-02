---
name: nsw-state-electorates
description: "Identify New South Wales, Australia state electoral districts at a point or in a bounding box. Return Spatial Services names, record dates and optional GeoJSON boundaries. Excludes federal divisions, voter enrolment and polling places."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "government"
  thecolab.source_owner: "NSW Spatial Services"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://mapprod3.environment.nsw.gov.au/arcgis/rest/services/EDP/Administrative_Boundaries/MapServer/2"
  thecolab.allowed_domains: "mapprod3.environment.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW state electoral districts

Check intersections on the [State Electoral District layer](https://mapprod3.environment.nsw.gov.au/arcgis/rest/services/EDP/Administrative_Boundaries/MapServer/2).
Give one WGS84 point or rectangle, in decimal degrees, longitude first.

```bash
python3 skills/nsw-state-electorates/scripts/cli.py --point 151.215,-33.857
python3 skills/nsw-state-electorates/scripts/cli.py --bbox 151.18,-33.90,151.23,-33.84 --json
python3 skills/nsw-state-electorates/scripts/cli.py --point 151.215,-33.857 --format geojson
```

ArcGIS receives the coordinates and filters by intersection. A box takes
west,south,east,north. For negative first coordinates use the equals sign.
Split boxes at the antimeridian. Report **all** matches on shared boundaries.
A location outside mapped districts gives a no-match error.

Use this for state district mapping. It cannot confirm voter enrolment
or determine which ballot applies to a person. ArcGIS object IDs can change.
Cite the layer, each UTC record update and UTC retrieval time. The newest
returned record date is not a redistribution date or election date.

GeoJSON contains full WGS84 polygons, including portions outside the box.
For large areas first request JSON without geometry. The response limit is
16 MB. Check paging and report any skipped features or missing IDs when partial.

[Data.NSW](https://www.data.nsw.gov.au/data/dataset/nsw-administrative-boundaries)
lists Creative Commons Attribution for the NSW Spatial Services dataset.
Retain the agency credit, layer notice © Land and Property Information 2015
and source link. Output selects fields, reformats timestamps and requests
WGS84 coordinates. See [source notes](references/source-notes.md).
