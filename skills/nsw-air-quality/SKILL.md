---
name: nsw-air-quality
description: "Check hourly air quality at New South Wales (Australia) monitoring stations, including Sydney and the Hunter. Get the published category and determining pollutant by station or region. No forecasts, full pollutant panels or health advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Air Quality NSW"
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
  thecolab.source_url: "https://www.airquality.nsw.gov.au/air-quality-in-my-area"
  thecolab.allowed_domains: "www.airquality.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW hourly air quality

Run from the skill folder. Omit the filter for the entire [Air Quality NSW map](https://www.airquality.nsw.gov.au/air-quality-in-my-area).

```bash
python3 scripts/cli.py --station Randwick
python3 scripts/cli.py --region "Upper Hunter" --json
python3 scripts/cli.py --json
```

Use a case-insensitive station or map region fragment, or an exact numeric
station ID with `--station`. Quote the station, type, purpose if given, hour
ending in AEST (UTC+10 year-round), category, determining pollutant and value
with unit. Include the source URL and UTC retrieval time. Some network stations
are outside NSW. A station category applies to that station alone.

The map reports only the pollutant determining the category. Particle values
are in µg/m³ and OZONE in parts per hundred million (pphm). Preliminary
readings can change and may include negative instrument values. Null means
unknown. Do not infer a missing reading, smoke source or health advice.

Check `meta.partial`, incomplete stations, skipped rows and unmatched region IDs.
Report gaps and use each row's own hour. The CLI omits future readings and
flags those over three hours old. Exit codes are 2 for invalid input or no match in a populated feed,
4 for blocked or rate limited, 5 for unavailable and 6 for unverifiable data.

[Data licence and attribution](https://www.airquality.nsw.gov.au/data-licence-statement)
cover the live data and trimmed fixture. Adapted from the Climate and
Atmospheric Science Branch, Department of Planning Industry and Environment
(DPIE), NSW Government. Crown copyright, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
subject to NSW Crown requirements. Preserve credit and identify changes.
See the licence statement for the requested scientific citation.

See `references/source-notes.md` for field conventions. Use
`scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.
