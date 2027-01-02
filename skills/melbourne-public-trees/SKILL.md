---
name: melbourne-public-trees
description: "Look up trees in the City of Melbourne, Australia urban forest inventory by asset ID or map area. Returns recorded species, precinct, street or park label, planting fields and coordinates. Dated snapshot only, no current presence or condition check."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "City of Melbourne"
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
  thecolab.source_url: "https://data.melbourne.vic.gov.au/explore/dataset/trees-with-species-and-dimensions-urban-forest/"
  thecolab.allowed_domains: "data.melbourne.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne public tree inventory

The [portal robots.txt](https://data.melbourne.vic.gov.au/robots.txt) disallows automated access to the API paths used here (`User-agent: *`, `Disallow: /api/`). Check that your use is allowed.

From this folder, request one City of Melbourne tree asset ID or a WGS84
box in decimal degrees (west, south, east, north). The portal filters
points inside the box. The CLI verifies returned coordinates locally.
Use a smaller box if more than 500 records match.

```bash
python3 scripts/cli.py --id 1023218
python3 scripts/cli.py --id 1942600 --json
python3 scripts/cli.py --bbox 144.925,-37.790,144.927,-37.788 --format geojson
```

- Cite the City of Melbourne, asset ID, source URL, portal processing
  timestamp (`latest_data`) and UTC retrieval time. Disclose possible
  staleness. Tree presence, condition and subsequent changes are unknown.
- Quote both planting fields when available. Before 2003 these reflect
  inventory entry. Preserve any date discrepancies and warnings. Never
  derive a tree's age. A null means unknown.
- JSON `meta.total` counts matches and `returned` counts verified rows.
  Report partial results and skipped IDs. GeoJSON uses longitude then
  latitude. An ID without a location has null geometry. A verified search
  with no match exits 0 with empty results. Exit 2 means invalid input or
  too many matches, 4 blocked, 5 unavailable and 6 changed or incomplete data.

[City of Melbourne urban forest dataset](https://data.melbourne.vic.gov.au/explore/dataset/trees-with-species-and-dimensions-urban-forest/),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Records filtered
and reformatted with date warnings. See [source notes](references/source-notes.md).
