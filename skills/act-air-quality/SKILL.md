---
name: act-air-quality
description: "Check Canberra air quality in the Australian Capital Territory. Look up hourly PM2.5, PM10, ozone and nitrogen dioxide, rolling CO and reported site AQI for Civic, Florey and Monash. Unverified observations only, excludes health advice and forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.place: "canberra"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "ACT Government"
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
  thecolab.source_url: "https://www.data.act.gov.au/resource/94a5-zqnn.json"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Canberra air monitoring

From the skill folder, run either command.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --station Monash --json
```

Omit the filter for all three stations. Exact station names Civic, Florey and
Monash are case insensitive. Report the station, observation time, units and
**unverified** status. Values can change after instrument or calibration checks.

- Particulate matter is in µg/m³, gases in parts per million. Carbon monoxide
  is an eight-hour rolling average. The other concentrations are one-hour
  readings. Site AQI is the unitless index as published. It does not show
  the dashboard's health category. Do not infer safety or give advice.
- Source timestamps lack offsets. The CLI interprets them as AEST (UTC+10)
  following the [ACT hourly PM2.5 display](https://www.act.gov.au/environment/air-quality/air-quality-health-advice-for-pm25/air-quality-pm25-1hr).
  Canberra civil clocks are one hour ahead during daylight saving.
- Null measurements are unknown and listed under `missing`. A reported zero
  remains zero. `meta.partial` indicates at least one missing measurement
  among returned stations. Incomplete station sets fail the whole lookup.

[Air Quality Monitoring Data](https://www.data.act.gov.au/d/94a5-zqnn)
© ACT Government, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The CLI selects and renames fields, adds offsets and converts numeric strings.
The fixture is a short extract. See [source notes](references/source-notes.md)
for coverage and verification.
