---
name: canterbury-air-quality
description: "Look up yesterday’s daily average PM10 and PM2.5 in Canterbury, New Zealand and the calendar-year pollution event counts by site or airshed. Use for the dated Environment Canterbury summary, excluding hourly readings, forecasts and health advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Environment Canterbury"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.ecan.govt.nz/data/air-quality-data"
  thecolab.allowed_domains: "www.ecan.govt.nz"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Canterbury daily air quality

Read the dated [Environment Canterbury summary](https://www.ecan.govt.nz/data/air-quality-data).
The [copyright terms](https://www.ecan.govt.nz/info/copyright) allow personal,
informational and non-commercial use only. Other use requires written permission.

Run from the repository root. The optional location filter matches a
substring ignoring case, accents, apostrophes, full stops and dashes.
Keep all matching location names and types.

```bash
python3 skills/canterbury-air-quality/scripts/cli.py
python3 skills/canterbury-air-quality/scripts/cli.py --location Christchurch --json
```

- Cite the observation date, location and retrieval time. The concentrations
  are midnight-to-midnight averages for the printed date (sometimes older than yesterday) in μg/m³, in New Zealand
  local time. No hourly readings or air safety assessments.
- Report event counts separately. They count days this calendar year with
  daily averages above 50 μg/m³ for PM10 or above 25 μg/m³ for PM2.5.
  In a multi-site airshed a day with one or more sites exceeding a threshold
  counts once for that pollutant. Never sum station counts for the airshed.
- Null values are unknown. If partial, mention missing fields and report
  `meta.invalid_readings` even for locations outside the filter.
  Include `meta.skipped_count` and `meta.skipped` for unreadable rows when present.
  See [source notes](references/source-notes.md)
  for freshness and coverage. JSON uses `scripts/provenance.py`.
  Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.

Environment Canterbury robots.txt excludes /search, which this lookup avoids.
