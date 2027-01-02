---
name: nt-bus-timetables
description: "Find Northern Territory, Australia public bus stops and scheduled departures by stop and service day for Darwin and Alice Springs. Uses official GTFS calendar exceptions and approximate time flags. No live predictions or journey planning."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "transport"
  thecolab.source_owner: "Northern Territory Department of Logistics and Infrastructure"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://dli.nt.gov.au/data-feeds/bus-gtfs/google-transit-darwin.zip"
  thecolab.allowed_domains: "dli.nt.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northern Territory public bus timetables

Run the following from the skill folder with Python 3.10+ and the repository library.

```bash
python3 scripts/cli.py stops --area darwin Palmerston --json
python3 scripts/cli.py departures --area darwin 925 --json
python3 scripts/cli.py stops --area alice 1000 --format geojson
python3 scripts/cli.py departures --area alice 85 --json
```

1. Choose `darwin` or `alice` (Alice Springs). Find the boarding point
   by name fragment or exact public stop code. Preserve leading zeros.
   Check similarly named stops. Use the returned **stop_id** for departures
   in that same area, as the code may differ.
2. Use `departures` with optional `--date YYYY-MM-DD`. The default is today
   in Australia/Darwin (ACST, UTC+09:30 year-round). Results are scheduled
   departures for the entire service date. Hours 24 and above continue past
   midnight. Check the preceding service date for early morning calls too.
3. Give the service date, stop, route, trip headsign, approximate flag, time
   and source. Darwin stop headsigns may be internal codes. Never infer a
   destination from those codes. No live delays, cancellations or school
   bus coverage promised. An empty schedule cannot confirm a cancellation.

For stops, `--bbox minLon,minLat,maxLon,maxLat` applies local inclusive point
containment. GeoJSON uses WGS84 longitude then latitude.
Each query downloads one official ZIP and returns every match.

The NT open data catalogue specifies Creative Commons Attribution for
[Darwin](https://data.nt.gov.au/dataset/bus-timetable-data-and-geographic-information-darwin)
and [Alice Springs](https://data.nt.gov.au/dataset/bus-timetable-data-and-geographic-information-alice-springs).
Credit the Northern Territory Department of Logistics and Infrastructure.
The CLI and trimmed fixtures reformat published schedules.
See [source notes](references/source-notes.md) for parsing and checks.
