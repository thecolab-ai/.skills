---
name: brisbane-bike-facilities
description: "Find council bicycle parking racks and bike repair stations in Brisbane, Queensland, Australia by suburb, location or map box. Returns map points, rack designs and bicycle capacity. No live vacancies or equipment status."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "transport"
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
  thecolab.source_url: "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/bicycle-racks"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane bicycle racks and repair stations

Run from the skill folder with Python 3.10+ and network access.

```bash
python3 scripts/cli.py repairs --suburb Murarrie
python3 scripts/cli.py racks --location "36 Baroona Road" --suburb Milton --json
python3 scripts/cli.py racks --bbox=153.028,-27.471,153.030,-27.470 --format geojson
```

- Choose `repairs` for council bike repair stations or `racks` for bicycle
  parking. Filter by exact suburb or a text fragment in the location or
  address, ignoring case. Common abbreviations and known suburb spelling
  variants match together, including St Lucia and St. Lucia. Retain the
  published labels. Combine filters or omit them for the full list.
- `--bbox` uses west,south,east,north in WGS84 degrees, inclusive. JSON
  longitude and latitude and GeoJSON points use **council map geometry**.
  The separate `column_longitude` and `column_latitude` values can differ.
  If `coordinate_conflict` is true, report the discrepancy and treat the
  precise location as uncertain.
- Keep separate records at one address. Give the reported capacity in
  bicycles and rack type separately. Null means unknown. Neither inventory
  confirms current vacancies, working tools or access.
- Include the source URL, snapshot (`latest_data`), update date in Brisbane
  time (AEST, UTC+10), UTC retrieval time, returned and total counts and
  warnings. Report skipped rows and count whenever `partial` is true.

[Bicycle racks](https://data.brisbane.qld.gov.au/explore/dataset/bicycle-racks/)
and [bike repair stations](https://data.brisbane.qld.gov.au/explore/dataset/bike-repair-stations/)
© Brisbane City Council 2026, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit council, link the licence and note changes. The CLI selects fields,
trims whitespace, renames coordinates and flags discrepancies.
See [source notes](references/source-notes.md).

The [data portal's robots.txt](https://data.brisbane.qld.gov.au/robots.txt)
disallows automated access to the dataset metadata and export paths.
The rule for `User-agent: *` is `Disallow: /api/`. Check that your use is allowed.
