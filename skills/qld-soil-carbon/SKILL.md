---
name: qld-soil-carbon
description: "Find historical Queensland, Australia soil surface carbon observations by map box, with laboratory method, sampling depth, soil class, clay, texture and land use where recorded. Excludes carbon stocks, credits, current conditions and farm advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "farming"
  thecolab.source_owner: "State of Queensland"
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
  thecolab.source_url: "https://spatial-gis.information.qld.gov.au/arcgis/rest/services/GeoscientificInformation/SoilsAndLandResource/MapServer/105"
  thecolab.allowed_domains: "spatial-gis.information.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland soil surface carbon

Run from the skill folder. Look up historical samples in a WGS84 map
box using west,south,east,north in decimal degrees.

```sh
python3 scripts/cli.py --bbox 152.408,-27.289,152.413,-27.285
python3 scripts/cli.py --bbox 151.6,-27.8,151.9,-27.3 --json
python3 scripts/cli.py --bbox 151.6,-27.8,151.9,-27.3 --page 10 --format geojson
```

- ArcGIS selects points intersecting the box. Each page contains up to 20
  observations in object ID order. Report the total and follow
  `meta.next_page` until null. The layer can change between calls.
  GeoJSON coordinates are longitude, latitude. An empty area or a page
  beyond the end is an error. Missing records leave conditions unknown.
- Quote the project, site, observation number, date, depth interval in
  metres and exact laboratory method with each surface carbon value.
  Only use percent when `carbon_unit` says so. For other methods it is
  null and the unit is unknown. The layer includes total carbon methods.
  Do not equate total and organic carbon or combine methods.
- Clay is percent where present. Nulls and “Not recorded” mean unknown.
  Dates describe historical samples. Layer freshness and current land
  use are unknown. Include source URL, attribution and UTC retrieval.
  No estimates of carbon stocks, sequestration, credits or suitability.

[Queensland soil surface carbon sites](https://www.data.qld.gov.au/dataset/queensland-soil-surface-carbon-sites)
© The State of Queensland 2025, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the State, link the licence and note filtering and formatting.
See [source notes](references/source-notes.md) for unit checks and limits.
