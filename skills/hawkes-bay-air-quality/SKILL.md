---
name: hawkes-bay-air-quality
description: "Check the latest daily PM10 and PM2.5 concentrations from Hawke’s Bay Regional Council in New Zealand for Napier, Hastings and Awatoto. Shows each monitoring site’s sample dates, excluding hourly data, forecasts and health advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "hawkes-bay"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Hawke's Bay Regional Council"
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
  thecolab.source_url: "https://data.napier.govt.nz/regional/hbrc/enviro_data/airquality/table.php"
  thecolab.allowed_domains: "data.napier.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hawke’s Bay daily air quality

Use the [council’s air quality monitor](https://www.hbrc.govt.nz/environment/environmental-data/air-quality/monitoring/)
for daily average particle concentrations. From the repository root list
all sites or match part of a station or area name, ignoring case.

```bash
python3 skills/hawkes-bay-air-quality/scripts/cli.py
python3 skills/hawkes-bay-air-quality/scripts/cli.py --site Napier --json
```

- Cite the station, source URL, retrieval time and **each pollutant’s own
  sample date**. PM10 and PM2.5 averages are in µg/m³. The council
  describes 24-hour averages and provides date labels without clock times.
- Retain stale flags. Null means unknown. Report any missing sites and
  partial data. No inference about exposure, safety or current conditions.
- © Hawke’s Bay Regional Council. The [website terms](https://www.hbrc.govt.nz/our-council/about-this-site/copyright-and-privacy/)
  require acknowledgement and restrict use to personal, informational and
  non-commercial purposes unless otherwise stated. The council separately
  licenses [open time series data](https://www.hbrc.govt.nz/our-council/open-data/time-series-data)
  under CC BY 4.0. No separate licence appears on this HTML summary.
- See [source notes](references/source-notes.md) for parsing and date limits.
  JSON uses `scripts/provenance.py`. Run `scripts/test_contract.py` offline and
  `scripts/smoke_test.py` live.
