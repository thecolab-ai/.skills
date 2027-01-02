---
name: melbourne-microclimate
description: "Find Melbourne, Australia microclimate sensors and their latest local temperature, humidity, pressure, wind, PM2.5, PM10 and noise readings. Includes parks, rooftops and tram stops. No forecasts, health ratings or citywide averages."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "City of Melbourne"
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
  thecolab.source_url: "https://data.melbourne.vic.gov.au/explore/dataset/microclimate-sensors-data/"
  thecolab.allowed_domains: "data.melbourne.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne microclimate observations

Find the last reported measurements at each matching City of Melbourne
sensor. Use from this folder. Omit filters to include every device.

```bash
python3 scripts/cli.py --location "Royal Park"
python3 scripts/cli.py --device ICTMicroclimate-04 --json
python3 scripts/cli.py --bbox 144.967,-37.819,144.969,-37.818 --format geojson
```

- Combine an exact device ID, a location substring (both ignore case) or
  WGS84 map bounds in west,south,east,north order in decimal degrees.
- Always report each sensor's time, location and stale flag. The City
  updates about every 15 minutes but some devices stop reporting for
  months. The CLI flags readings older than 30 minutes as stale. Times
  include UTC and Australia/Melbourne local time (AEST or AEDT).
- Air temperature is in °C, relative humidity in %, pressure in hPa, wind
  and gust speed in m/s, direction in degrees, particle concentrations
  in µg/m³ and noise in dB. A null is unknown. A zero is a source reading.
  Report any fields outside the data dictionary's measurement ranges.
- A reading describes one device at its timestamp. Avoid treating devices
  as simultaneous, or inferring city averages, forecasts or health ratings.
  When a device has distinct readings at the same latest timestamp, all
  are returned and `tied_latest_devices` identifies the device.

[City of Melbourne, Microclimate sensors data](https://data.melbourne.vic.gov.au/explore/dataset/microclimate-sensors-data/)
is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit the
City. This skill selects records and adds local times and flags.
[robots.txt](https://data.melbourne.vic.gov.au/robots.txt) disallows automated access to this path (`/api/`). Check that your use is allowed.
See [source notes](references/source-notes.md) for units and query details.
