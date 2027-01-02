---
name: melbourne-developments
description: "Look up major building projects in the City of Melbourne, Australia by address, stage, area, completion year or map box. Returns recorded or proposed floors, homes, hotel and serviced units, office and retail space. Excludes minor works and live site checks."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Melbourne time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "housing-and-property"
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
  thecolab.source_url: "https://data.melbourne.vic.gov.au/explore/dataset/development-activity-monitor/"
  thecolab.allowed_domains: "data.melbourne.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne major developments

Use the City's Development Activity Monitor for selected major developments
in the municipality. It does not cover every application or building permit.
Quote the published stage and data processing date. A stage may reflect a
management plan or other indicator. Current work on site is unverified.

```sh
python3 scripts/cli.py --address 'Zen Apartments' --completed 2012
python3 scripts/cli.py --area Docklands --stage 'under construction' --limit 3 --json
python3 scripts/cli.py --bbox 144.9398,-37.8121,144.94,-37.812 --format geojson
```

- Combine any filters. `--address` matches a substring and `--area` matches
  a CLUE area exactly, ignoring case. Melbourne CBD and Melbourne (CBD) match
  both spellings. `--stage` accepts applied, approved, under construction or
  completed. `--completed` takes the local completion year from 2002.
- `--bbox` uses inclusive WGS84 west,south,east,north bounds on property
  points. Filters run locally on one complete export. `--format geojson`
  returns points, `--json` returns records. Sort order is address then key.
  Report `returned` of `total` matching records, including `partial` when
  `--limit` cuts the list (default 20, maximum 200).
- Keep separate development keys. A record can describe one building in
  a complex or an alternative proposal on the same site. Do not add them up
  as future supply. Null is unknown. Historical zeros can reflect uncollected
  fields. Use `meta.units` for floor areas, beds and combined accommodation.
  Floors are above ground. Counts may be proposed.
- Keep the source link, UTC retrieval time, catalogue processing timestamp
  (`latest_data`), stage and warnings. Processing more than 180 days ago
  triggers a freshness warning. Exit 2 means invalid input or no match,
  3 missing time zone, 4 blocked, 5 unavailable and 6 changed or incomplete data.

[City of Melbourne, Development Activity Monitor](https://data.melbourne.vic.gov.au/explore/dataset/development-activity-monitor/)
is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the City, link the licence and identify changes. For the API,
robots.txt disallows automated access to this path; check that your use is allowed.
See [source notes](references/source-notes.md) for collection limits.
