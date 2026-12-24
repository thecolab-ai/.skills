---
name: vic-air-quality
description: "Check EPA Victoria (Australia) air quality by monitoring site or region, including hourly and rolling particle and gas readings, visibility, categories and regional forecasts. No historical series, exposure estimates or advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "environment"
  thecolab.source_owner: "Environment Protection Authority Victoria"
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
  thecolab.source_url: "https://www.epa.vic.gov.au/check-air-and-water-quality"
  thecolab.allowed_domains: "www.epa.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victoria air quality

Run from the skill folder to read [EPA Victoria's air quality map](https://www.epa.vic.gov.au/check-air-and-water-quality).

```bash
python3 scripts/cli.py sites --site Mildura
python3 scripts/cli.py sites --region "Central" --json
python3 scripts/cli.py forecasts --region Melbourne --json
```

Omit filters for the entire feed. Names match case-insensitive fragments.
Use site names for observations. Forecasts include centres such as Melbourne
as well as districts. A site's district can differ from a forecast centre.

- Report the site ID, name, type, category, measurement period, value and
  unit. Separate sensors from standard monitors even when their names match.
  Keep Particles distinct from PM2.5 and PM10. Preserve EPA's labels including
  Visibility and No data. A number can be present without a category.
- Keep hourly, eight-hour and 24-hour averages separate. An absent series
  gives no reading. Null means unknown. Never substitute a rolling average
  for a missing hourly value.
- Give forecasts with their validity window. All timestamps are UTC (Z).
  Victoria uses Australia/Melbourne, UTC+10 in standard time and UTC+11
  during daylight saving. Include the source URL and retrieval time.
- Check `meta.partial`, `meta.skipped` and row `issues`. Report gaps.
  Report observations over three hours old and expired forecasts as
  historical only. Future intervals are excluded. Readings are local to monitors and may be revised.
  Provide source data only, without advice.

[Copyright](https://www.epa.vic.gov.au/copyright) covers the data and
trimmed example. © Copyright State Government of Victoria.
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) excludes images,
branding and third-party material. Retain the attribution and indicate changes.
See the [disclaimer](https://www.epa.vic.gov.au/content-disclaimer).

See `references/source-notes.md` for field details. Use
`scripts/test_contract.py` offline and `scripts/smoke_test.py` for live checks.

EPA Victoria requests at least two seconds between calls in robots.txt.
