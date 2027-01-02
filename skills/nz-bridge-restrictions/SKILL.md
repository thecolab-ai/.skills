---
name: nz-bridge-restrictions
description: "Search NZTA bridge restriction points in New Zealand for 50MAX state highways, 50MAX local roads or HPMV Higher Mass local roads. Filter by bridge name, road, council or map box. No route, permit or crossing advice."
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
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/50Max_RoadRestrictions/FeatureServer"
  thecolab.allowed_domains: "services.arcgis.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZTA heavy-vehicle bridge restriction points

Look up published points only. A record or its absence cannot establish
permission to cross. Never infer route suitability, permit validity, weight
limits or the current condition of a bridge.

Run with Python 3.10+ from this folder. Pick one layer per search.

```bash
python3 scripts/cli.py 50max-state --query "Fox River"
python3 scripts/cli.py 50max-local --query "Ōtaki Gorge" --json
python3 scripts/cli.py hpmv-local --bbox 176.17,-38.52,176.18,-38.51 --format geojson
```

| Layer | Published coverage | Search fields |
|---|---|---|
| `50max-state` | 50MAX state highway bridges | Name, structure, SH label, BSN and network area |
| `50max-local` | 50MAX local bridges | Name, road and road controlling authority (RCA) |
| `hpmv-local` | HPMV Higher Mass local bridges | Bridge name, authority and island |

- Text matches substrings ignoring case, repeated spaces, apostrophes,
  dash style and macrons.
  Check the full label before reporting a match. Names can repeat.
- Use `--bbox west,south,east,north` in WGS84 degrees, alone or with text.
  This tests mapped points only. Coordinates use longitude,latitude order.
  Use `--format json` or `--json` for JSON rows.
- Include the layer, source URL, matching and total point counts, edit and
  retrieval times (UTC), any age warning, skipped IDs and all status fields. The edit time covers the
  layer. Individual records can be older. Preserve any awaiting verification
  labels. Blank values are unknown. A layer with no points exits 6, never as
  "no restrictions". Unmatched filters on a fully read register exit 2. With skipped
  points that could match, or unverifiable paging, the lookup exits 6.
- This excludes local road line restrictions, programme participation,
  HPMV state highway coverage, permits and live closures. Do not combine
  layers into a route check.

NZ Transport Agency Waka Kotahi [50MAX](https://www.arcgis.com/home/item.html?id=684819a1270c4b1eacda0ad9f72d55e5)
and [HPMV](https://www.arcgis.com/home/item.html?id=67b91762edb8491da20d76532496577f)
data are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit NZTA. Selected fields are filtered, trimmed and mapped to WGS84.
NZTA does not guarantee completeness or accuracy. See [source notes](references/source-notes.md).

The ArcGIS service returned HTTP 403 for robots.txt even though the public layer was readable.
