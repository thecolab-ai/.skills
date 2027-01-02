---
name: tas-air-quality
description: "Check current PM2.5, PM10, hourly average PM2.5 and reported air quality categories at EPA Tasmania stations in Australia, including Hobart and Launceston. Indicative readings only, excluding smoke forecasts and health advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "EPA Tasmania"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://epa.tas.gov.au/environment/air/monitoring-air-pollution/monitoring-data/real-time-air-quality-data-for-tasmania/all-sites-table"
  thecolab.allowed_domains: "epa.tas.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tasmania air quality

Run from the skill folder. Omit the station for all sites in the current
table. Use an exact name, ignoring case. A unique name before parentheses
also works, so Hobart selects Hobart (New Town).

```bash
python3 scripts/cli.py
python3 scripts/cli.py --station Hobart --json
```

- Report the full station name, `observed_at` and concentrations in µg/m³.
  Distinguish current PM10 and PM2.5 from the hour-average PM2.5 used for
  the published category. Quote the category as supplied. These readings
  are indicative and cannot establish a breach of air quality standards.
- The [EPA Tasmania table](https://epa.tas.gov.au/environment/air/monitoring-air-pollution/monitoring-data/real-time-air-quality-data-for-tasmania/all-sites-table)
  uses AEST (UTC+10) year-round. Tasmanian daylight saving time is one hour
  ahead. `latest_data` is the table creation time, `retrieved_at` is UTC.
- Null means unavailable. Quote `unavailable_reason`. Readings older than
  an hour are withheld. A table older than an hour fails the lookup.
- EPA Tasmania licenses these data under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
  Credit EPA Tasmania, link the licence, describe changes and distribute
  adaptations under the same licence. The CLI filters and reformats the
  table with explicit offsets. The fixture is a trimmed extract under the
  same data licence. EPA Tasmania does not endorse use of the data.

See [source notes](references/source-notes.md) for parsing and tests.
