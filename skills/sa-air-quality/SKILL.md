---
name: sa-air-quality
description: "Look up South Australian EPA air quality measurements by station or region, including Adelaide PM2.5, PM10, ozone, nitrogen dioxide and sulphur dioxide hourly and rolling concentrations. No forecasts, categories or health advice."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Adelaide time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Environment Protection Authority South Australia"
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
  thecolab.source_url: "https://www.epa.sa.gov.au/air_quality/rss"
  thecolab.allowed_domains: "www.epa.sa.gov.au,data.sa.gov.au,researchdata.edu.au,creativecommons.org"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# South Australian air quality

Run `scripts/cli.py` for the latest [EPA concentration report](https://www.epa.sa.gov.au/air_quality/rss).

```bash
python3 scripts/cli.py --place "North Haven"
python3 scripts/cli.py --place Whyalla --json
python3 scripts/cli.py --json
```

- A case-insensitive substring matches either the EPA region or site. Omit the filter for the full latest station table. An unknown place fails. The older hours in the feed are outside scope.
- Give the report hour, averaging period and units with each result. Particle fields ending in `ug_m3` are micrograms per cubic metre (µg/m³). Gases are parts per million (ppm). `1h`, `4h`, `8h` and `24h` denote averaging windows. Only the documented 8-hour CO average is returned.
- These instrument readings are indicative and unvalidated. Null means unknown. Blank, N/A and unreadable values are returned as null. N/A and unreadable values (including marked-up measurement cells) in matching stations also set partial and are listed in meta.unavailable by station and pollutant. Keep negative readings and zeros as published. No forecasts, alerts, health advice or assessment of exposure.
- `meta.latest_data` assumes Australia/Adelaide local time (ACST or ACDT) because the source omits an offset. Retrieval is UTC. The skill warns on reports over three hours old and rejects future reports, ambiguous or nonexistent daylight saving hours and incomplete station lists. Show the dated `source_page` link when reporting results.
- Exit 2 indicates bad input, 3 missing time zone data, 4 blocked or rate limited, 5 network failure and 6 changed or unusable data.

[Recent Air Quality](https://data.sa.gov.au/data/dataset/recent-air-quality), Environment Protection Authority South Australia. The [dataset licence record](https://researchdata.edu.au/recent-air-quality/1952636) specifies [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/). Retain attribution and note filtering and reformatting. See the [EPA disclaimer](https://www.epa.sa.gov.au/disclaimer).

See [source notes](references/source-notes.md) for feed coverage and verification.
