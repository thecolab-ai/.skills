---
name: gold-coast-road-closures
description: "Gold Coast, Queensland, Australia temporary road closures by street, suburb or map box. Reads mapped sections with operating hours, closure type, dates and council references. Includes footpath and parking lane records. No current access verdict."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "gold-coast"
  thecolab.category: "transport"
  thecolab.source_owner: "City of Gold Coast"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://services.arcgis.com/3vStCH7NDoBOZ5zn/arcgis/rest/services/Temporary_Road_Closure/FeatureServer/0"
  thecolab.allowed_domains: "services.arcgis.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gold Coast temporary road closures

From the skill folder, combine a street substring or WGS84 map box with
exact council reference, suburb, extent or category filters.

```bash
python3 scripts/cli.py --reference TRCE/2026/202
python3 scripts/cli.py --extent 'Full Closure' --category 'Special Event' --suburb 'Surfers Paradise'
python3 scripts/cli.py --street 'Jefferson Lane' --suburb 'Palm Beach' --json
python3 scripts/cli.py --bbox 153.4289,-28.002,153.4291,-28.0018 --format geojson
```

- Matching ignores case, accents, quotes and dash styles. Omit filters for the full listing. A reference can
  span multiple sections. Total and returned counts refer to sections.
  Identifiers in examples can expire when the council refreshes its map.
- Quote the dates, hours, comments, extent and category together.
  A council active label can appear on future, past or undated records.
  No current access, safety or route inference. The layer includes
  footpaths and parking lanes. Times are Queensland AEST (UTC+10).
- Quote the layer edit (`latest_data`), UTC retrieval time, source and
  warning. Individual update times are unknown. JSON null indicates
  missing or suspect information. Preserve suspect date flags. Check
  `partial` for missing suburb, street or geometry and skipped records.
  Report `skipped_count` and the IDs, references and reasons in `skipped`.
  Location counts cover readable sections. A miss with skipped records
  exits 6. Only a verified empty layer returns an empty success.
- Boxes use west,south,east,north in decimal degrees, including lines
  crossing the boundary. GeoJSON returns full MultiLineStrings, or
  null for unmapped records outside of box queries. Filters run locally.
  See `references/source-notes.md` for completeness and date checks.

Credit [City of Gold Coast, Temporary Road Closure](https://www.arcgis.com/home/item.html?id=e4e3650db4b443a19aecd556ae8839d4)
under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).
Filters, projection, date conversions and flags added.

The ArcGIS service returned HTTP 403 for robots.txt even though the public layer was readable.
