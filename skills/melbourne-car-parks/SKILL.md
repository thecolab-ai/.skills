---
name: melbourne-car-parks
description: "Look up City of Melbourne, Australia off-street parking capacity by census year, area, address or map box. Find commercial paid parking sites or area totals split by commercial, private and residential use. No live spaces, hours, prices or street parking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "transport"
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
  thecolab.source_url: "https://data.melbourne.vic.gov.au/explore/dataset/off-street-car-parks-with-capacity-and-type/"
  thecolab.allowed_domains: "data.melbourne.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne off-street car parks

Use the City of Melbourne Census of Land Use and Employment (CLUE) for historical
capacity within the municipality. A property may have several types of parking.
Commercial means public paid parking. Private spaces serve staff, visitors or
customers at non-residential properties. Residential spaces belong to residential
buildings or properties. Never infer current operation, vacancies, access terms,
prices or hours from these counts.

```sh
python3 scripts/cli.py areas 2025 --area Docklands --json
python3 scripts/cli.py sites 2025 --address 'Crown Casino'
python3 scripts/cli.py sites 2025 --bbox 144.949,-37.794,144.95,-37.793 --format geojson
```

- Supply a census year (2002–2025 when verified, Melbourne local years). `areas`
  gives all published area/type groups for that year. Missing groups are unknown.
  Both commands accept `--area` for an exact CLUE small area, ignoring case.
- `sites` returns commercial properties only, largest first. `--address` matches
  a case-insensitive substring. `--limit` defaults to 20 (1–500).
  `--bbox` uses inclusive WGS84 west,south,east,north bounds on property points,
  filtered locally. These are not necessarily entrances. GeoJSON preserves
  unknown locations as null geometry unless a box excludes them.
- Use `--json` on either command. Quote the census year (`meta.latest_data`),
  spaces, City attribution, source URL and UTC retrieval time. Report
  `returned` of `total` confirmed matches, `partial` for any limit or map
  exclusions, and `unlocated_excluded`. `paging_complete` describes source reads.
  Exit 2 means invalid input or no confirmed match, 3 missing time zone,
  4 blocked or rate limited, 5 unavailable and 6 inconsistent data.

[City of Melbourne CLUE parking data](https://data.melbourne.vic.gov.au/explore/dataset/off-street-car-parks-with-capacity-and-type/)
is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Attribute the City,
link the licence and identify changes. For the API, robots.txt disallows automated access to this path; check that your use is allowed.

See [source notes](references/source-notes.md) for grouping and reconciliation.
