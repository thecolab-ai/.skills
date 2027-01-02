---
name: brisbane-bikeway-counts
description: "Look up daily cyclist, pedestrian and scooter counts at automated Brisbane, Australia bikeway counters by date, site or map area. Historical council survey table only. Excludes manual surveys, attachments and live traffic."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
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
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.brisbane.qld.gov.au/explore/dataset/bikeway-counts/"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane automatic bikeway surveys

Read one historical survey day from the skill folder. At verification the
online table covered 2022–2025. Manual counts, older attachments and
real-time conditions are outside this lookup.

```bash
python3 scripts/cli.py --site A032 --json
python3 scripts/cli.py --date 2024-02-29 --place "Go Between"
python3 scripts/cli.py --bbox 153.031,-27.473,153.032,-27.472 --format geojson
```

- Default to the latest survey day across the table. Include its date in
  Brisbane local time (AEST, UTC+10 all year) and the UTC retrieval time.
  The CLI never searches earlier days to fill gaps at one site.
- Combine a case-insensitive place substring, exact site ID and inclusive
  local point containment in a WGS84 map box (west,south,east,north in
  degrees). GeoJSON gives points in longitude, latitude order. JSON
  returns meta and results.
- Quote daily counts by site ID and mode. A null count means unknown.
  A missing mode has no column at that site. Keep separate counters on
  the same bridge distinct. The data cannot establish full-day coverage
  or unique users.
- Report total matches and missing values. Results cover all matches
  for one day among counters with survey columns. The directory also
  lists sites without a matching column. These are counted separately.

Credit Brisbane City Council under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The CLI joins [bikeway counts](https://data.brisbane.qld.gov.au/explore/dataset/bikeway-counts/)
and [counter locations](https://data.brisbane.qld.gov.au/explore/dataset/bikeway-counts-counter-locations/).
The portal's [robots.txt](https://data.brisbane.qld.gov.au/robots.txt)
disallows automated access to this API path. Check that your use is allowed.
See `references/source-notes.md` for completeness checks.
