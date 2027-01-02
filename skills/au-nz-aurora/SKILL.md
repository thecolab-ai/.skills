---
name: au-nz-aurora
description: "Look up NOAA OVATION short-term aurora forecast grid values around Australia and New Zealand at the nearest grid point or inside a small box. Includes model observation and forecast times. No local visibility probabilities, alerts or viewing recommendations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz,au"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "NOAA Space Weather Prediction Center"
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
  thecolab.source_url: "https://services.swpc.noaa.gov/json/ovation_aurora_latest.json"
  thecolab.allowed_domains: "services.swpc.noaa.gov"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Aurora over Australia and New Zealand

Use the [NOAA OVATION feed](https://services.swpc.noaa.gov/json/ovation_aurora_latest.json)
for short-term aurora model values. The raw integer `Aurora` has no unit
in this feed. Do not interpret it as a probability of seeing aurora.
A zero overhead does not rule out aurora elsewhere in the sky. There is
no local darkness, cloud, horizon or sighting information.

```sh
python3 scripts/cli.py --point 147.33 -42.88
python3 scripts/cli.py --point 168.35 -46.41 --json
python3 scripts/cli.py --point -176.55 -43.95
python3 scripts/cli.py --bbox 158,-56,160,-54 --format geojson
```

Supply WGS84 longitude then latitude. The window runs from 110°E east to
175°W between 57°S and 10°S. Each axis rounds to the nearest degree,
ties east or north. A west,south,east,north box up to 10° on each axis
selects integer points inside or on the edges. Split boxes at the date
line and use `--bbox=...` for a negative west bound. Both ±180 mean the
same meridian. The full grid is fetched once and filtered locally.

JSON returns `results` with longitude, latitude and aurora. GeoJSON returns
Point features. Both include `meta` with the selected total, paging completion,
source, retrieval time, observation time (`latest_data`) and forecast time
in UTC. Quote both model times. If `partial`, give `skipped_count` and
`skipped` for the whole grid and `returned` versus `total` for the requested
points. Missing values are unknown. Never substitute zero. [NOAA describes](https://www.spaceweather.gov/products/aurora-30-minute-forecast)
a typical lead of 30–90 minutes, which can disappear when solar wind data
are unavailable. A recent forecast may already have passed. The CLI flags
this and warns about observations older than 30 minutes or forecasts over
15 minutes past. See [source notes](references/source-notes.md).

[NOAA/NWS terms](https://www.weather.gov/disclaimer) place information in
the public domain unless otherwise marked and allow lawful use without
charge. Do not claim copyright in it, imply endorsement or present these
selected, longitude-adjusted points as an official unaltered product.
