---
name: palmerston-north-parking
description: "Find Palmerston North, New Zealand mobility parks, motorcycle parks, taxi stands, loading zones and parking restriction labels on the council map by bounding box. No live occupancy, street address search or prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "manawatu-whanganui"
  thecolab.place: "palmerston-north"
  thecolab.category: "transport"
  thecolab.source_owner: "Palmerston North City Council"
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
  thecolab.source_url: "https://geosite.pncc.govt.nz/arcgis/rest/services/Public/WEB_Parking/MapServer"
  thecolab.allowed_domains: "geosite.pncc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Palmerston North Parking

Choose one layer from the [city parking map](https://maps.pncc.govt.nz/localmaps/viewer/?webmap=5041cb1479f6411f908f9d75e9376c69).
Use `mobility`, `taxi`, `motorcycle` or `loading` for mapped points with
on/off-street, metered and underground flags. Use `restrictions` for
line segments and their source labels, such as P120 or No Stop.

```bash
python3 scripts/cli.py mobility --json
python3 scripts/cli.py loading --bbox 175.611,-40.356,175.614,-40.353
python3 scripts/cli.py restrictions --bbox 175.608,-40.36,175.616,-40.353 --format geojson
```

- The CLI locally selects whole features intersecting the optional west,south,east,north
  box in WGS84 decimal degrees. Coordinates are longitude then latitude.
  JSON includes geometry on each row. GeoJSON returns a FeatureCollection.
- `meta.total` counts features in that selection, not free spaces. Report the
  layer, UTC retrieval time and **unknown source date**. The map can be stale.
  Preserve labels literally. A metered flag gives no price, payment obligation or
  hours. No inference about current rules, eligibility or availability is supported.
- Exit 2 means invalid input or no features in the box. Exit 4 indicates blocked
  access or rate limiting, 5 a network failure and 6 changed or incomplete data.
- Palmerston North City Council supplies these [map layers](references/source-notes.md)
  under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  Retain attribution and indicate filtering and field renaming.
  [robots.txt](https://geosite.pncc.govt.nz/robots.txt) disallows automated access
  to this path. Check that your use is allowed.
