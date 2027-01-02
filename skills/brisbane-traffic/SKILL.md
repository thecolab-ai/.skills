---
name: brisbane-traffic
description: "Look up Brisbane, Australia monthly road corridor traffic volumes, weekday vehicle counts, peak travel times and speeds from Brisbane City Council. Includes route endpoints. Excludes real-time conditions and individual intersection readings."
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
  thecolab.source_url: "https://data.brisbane.qld.gov.au/explore/dataset/traffic-management-key-corridor-monthly-performance-report/"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane monthly corridor traffic

Run from the skill folder with Python 3.10+ and internet access.

```bash
python3 scripts/cli.py --road "Inner City Bypass"
python3 scripts/cli.py --month 2024-01 --site 4 --json
```

- Omit filters for the latest reported month across all monitored corridors.
  Choose a month with `--month YYYY-MM`. Combine a case-insensitive
  substring of the corridor name with an exact numeric site ID.
- Keep the route name and start and end intersections together. Several
  corridors have directional names. Do not combine their measurements.
  This covers selected council roads only.
- Report average weekday vehicles/day separately from peak vehicles/hour,
  travel times in seconds and speeds in km/h. Morning peak covers
  07:00–09:00 and evening peak 16:00–19:00 Brisbane time (AEST, UTC+10
  year-round). Source NA means incomplete or incorrect data. Return
  unknown for missing values and preserve all other measures.
- JSON gives meta and results. Report `report_month`, total matches and UTC
  retrieval time. The CLI flags months more than two calendar months old.
  Results cover the selected report only and cannot establish current delays.

Credit Brisbane City Council under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The CLI joins [monthly reports](https://data.brisbane.qld.gov.au/explore/dataset/traffic-management-key-corridor-monthly-performance-report/)
to [route descriptions](https://data.brisbane.qld.gov.au/explore/dataset/traffic-management-key-corridor-monthly-performance-report-routes/)
and renames fields. The portal's [robots.txt](https://data.brisbane.qld.gov.au/robots.txt)
disallows automated access to this API path. Check that your use is allowed.
See `references/source-notes.md` for completeness checks.
