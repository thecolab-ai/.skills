---
name: brisbane-flood-overlay
description: "Find Brisbane City Plan flood overlay codes at a point or in a small box in Queensland, Australia. Choose Brisbane River, creek and waterway, or overland flow mapping. No live warnings, risk ratings or parcel decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Brisbane City Council"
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
  thecolab.source_url: "https://services2.arcgis.com/dEKgZETqwmDAh1rP/arcgis/rest/services/Flood_overlay_Brisbane_River_flood_planning_area/FeatureServer/0"
  thecolab.allowed_domains: "services2.arcgis.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane City Plan flood overlay

Run in this skill directory. Select one Council layer per call, either
`river` (Brisbane River), `creek` (creek/waterway) or `overland` (overland flow).

```bash
python3 scripts/cli.py river --point 153.005 -27.477 --json
python3 scripts/cli.py creek --bbox 153.048430,-27.493261,153.048433,-27.493258 --format geojson
python3 scripts/cli.py overland --bbox 153.035,-27.506,153.037,-27.504 --json
```

ArcGIS receives WGS84 longitude then latitude or a west,south,east,north
box up to 0.02 degrees per side. The service tests intersection, including
boundaries. JSON returns attributes for up to 2,000 polygons, subject to
the service limit. GeoJSON returns up to 50 full WGS84 polygons
which can extend beyond the box. A large polygon can exceed the response
limit even for a point. Use JSON for categories alone.

Keep `OVL2_CAT` and `OVL2_DESC` together. `DESCRIPTION` is the extra source
label and may be null. `meta.category_counts` counts returned polygons per
code. One code can cover many polygons. Report any `skipped_count` and
`skipped_ids` alongside the total. Cite the layer, `map_reference`, UTC data edit timestamp
(`latest_data`), UTC retrieval time and the warning. Brisbane uses AEST
(UTC+10 all year). Edits over a year old are flagged as stale. Effective
date and present conditions are unknown.

Planning boundaries can differ from parcels and lag development approvals.
A missing intersection leaves coverage unknown. Never infer property risk,
permitted development, live flooding, safety or warnings from these layers.

© Brisbane City Council, City Plan 2014 flood overlay
[river](https://brisbane.hub.arcgis.com/maps/ba6dd4bd03574fb188d1422fd6ae6907_0),
[creek](https://brisbane.hub.arcgis.com/maps/581b1050104841849544d38fa9ee1b2f_0)
and [overland flow](https://brisbane.hub.arcgis.com/maps/e0839d26d85a429c8f64669ba69cfae7_0).
Filtered, reprojected and reformatted under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
See [source notes](references/source-notes.md).

ArcGIS refused robots.txt with HTTP 403, so its crawler rules could not be verified.

A verified empty map selection exits 0. Flood conditions remain unknown.
