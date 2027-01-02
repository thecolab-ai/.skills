---
name: nz-evroam
description: "Check New Zealand EVRoam charging stations for reported connector operating status, kW, plug types, cost flags, parking and 24-hour access by place, operator or map box. No live vacancy, prices or routing."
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
  thecolab.source_url: "https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/EV_Roam_charging_stations/FeatureServer/0"
  thecolab.allowed_domains: "services.arcgis.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ EVRoam

Run from this skill directory.

```bash
python3 scripts/cli.py --query "Newmarket Substation"
python3 scripts/cli.py --query Ormiston --plug "Type 2 Socketed" --json
python3 scripts/cli.py --bbox 174.76,-36.88,174.79,-36.86 --format geojson
```

- Search part of an address, operator or site name. Plug names match exactly,
  ignoring case. Both filters select sites and keep **all** connector groups.
  Unknown plug names and unmatched text queries are errors. Omit filters for
  the whole published layer. Use `eeca-ev-chargers-nz` for district metrics.
- Boxes select points locally by inclusive WGS84 bounds in decimal degrees
  west,south,east,north. A box can contain no sites. GeoJSON returns point
  features with the same metadata as JSON.
- Report count, plug label, AC/DC, rated kW and operating status together.
  A site can report several states for one plug type. Operative does not
  mean vacant. Never infer simultaneous charging capacity, prices or a
  session guarantee from plug counts, parking counts or cost flags.
- Show the UTC layer edit and retrieval times. The source supplies no
  per-connector observation time. The 24-hour flag refers to local access.
  Preserve the time-limit text verbatim, as the layer gives no unit.
- Attribute the [NZTA EVRoam layer](https://www.arcgis.com/home/item.html?id=238dd4298c0445d8ac8567eefe22413e)
  under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  The CLI restructures operator-supplied records. See
  [source notes](references/source-notes.md) for freshness and coverage.
