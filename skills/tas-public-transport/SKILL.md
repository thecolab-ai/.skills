---
name: tas-public-transport
description: "Find Tasmanian public transport stops and scheduled bus and ferry departures by stop and service day in Australia, including Hobart and Launceston. No live predictions or journey planning."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.category: "transport"
  thecolab.source_owner: "Tasmanian Department of State Growth"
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
  thecolab.source_url: "https://www.transport.tas.gov.au/__data/assets/file/0011/557615/tas_gtfs.zip"
  thecolab.allowed_domains: "www.transport.tas.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tasmania public transport

Use Python 3.10+ with time zone data and the repository library. Run from this skill directory.

```bash
python3 scripts/cli.py stops "Brooke Street Pier" --json
python3 scripts/cli.py departures 7000119 --json
python3 scripts/cli.py stops "Hobart Interchange" --bbox 147,-43,148,-42 --format geojson
python3 scripts/cli.py departures 7000030 --json
```

Search by name fragment or exact stop code. Check the boarding point
and direction, then use its **stop_id** for departures. The optional
`--bbox west,south,east,north` includes points on the boundary and filters
locally. GeoJSON coordinates are WGS84 longitude then latitude.

Give the stop, operator, route, headsign, approximate flag and scheduled
times with service date and source. Route types 3 and 4 mean bus and ferry.
Use `--date YYYY-MM-DD` on departures for a particular service day. Default
is today in Australia/Hobart (AEST or AEDT). Hours 24 and above extend into
the next day. Check the preceding service date for early morning calls too.
Pickup types 2 and 3 require contacting the operator or driver respectively.

The [Tasmanian Government timetable](https://www.transport.tas.gov.au/public_transport/gtfs-data)
is refreshed periodically. Accuracy and completeness are not guaranteed.
An unmatched service does not establish a cancellation. There are no live
delay predictions. Attribute Public Transport Tasmania, Tasmanian Government,
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI and
trimmed fixture reformat the schedules. See [source notes](references/source-notes.md).
