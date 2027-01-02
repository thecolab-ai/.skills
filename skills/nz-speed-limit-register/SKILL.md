---
name: nz-speed-limit-register
description: "Retrieve certified New Zealand National Speed Limit Register records intersecting a point or small map box. Compare overlapping, historical, variable and permanent speed records, dates and legal references. No current driving limit verdict or ordinary temporary works coverage."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "NZ Transport Agency Waka Kotahi"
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
  thecolab.source_url: "https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/SpeedLimitZoneFull__View/FeatureServer/0"
  thecolab.allowed_domains: "services.arcgis.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ National Speed Limit Register

Run from this skill directory. Use for register research only. Never state a
current driving limit from these results. The dataset includes historical
and overlapping records, can disagree with signs and excludes ordinary
temporary restrictions such as road works.

```bash
python3 scripts/cli.py --point 174.7633,-36.8485
python3 scripts/cli.py --bbox 174.762,-36.849,174.765,-36.847 --json
python3 scripts/cli.py --point 174.775,-41.292 --format geojson
```

- Supply one WGS84 point (longitude,latitude) or box (west,south,east,north)
  in decimal degrees, up to 0.05 degrees per side. Use the equals form for
  negative longitude. NZTA filters by intersection upstream. GeoJSON returns
  full polygons in WGS84. Large polygons may require attribute-only JSON.
- Keep all intersections. Multiple geometries can share a record ID.
  Overpasses, opposing lanes, variable speeds and expired records may overlap.
  Quote category, speed values in km/h, date fields, lane details, conditions
  and legal references together. A missing value or no intersection leaves
  the answer unknown. Never select one of several records as authoritative.
- Source timestamps are preserved as epoch milliseconds and rendered in
  UTC. Keep any local time wording in the source conditions. An old date
  such as 1900 may be a placeholder. See [source notes](references/source-notes.md)
  for record and system date distinctions.
- Attribute [NZ Transport Agency Waka Kotahi](https://www.arcgis.com/home/item.html?id=aa376f1f2f3643bdac4d18855229239c).
  The source uses [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  The CLI filters records, removes shape area/length and adds UTC renderings.
