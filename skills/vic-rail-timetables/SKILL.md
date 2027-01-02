---
name: vic-rail-timetables
description: "Find Melbourne tram stops, Melbourne metropolitan and Victorian regional train platforms and their scheduled departures in Australia. Includes published wheelchair flags and service-day exceptions. No live predictions or journey planning."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "transport"
  thecolab.source_owner: "Victorian Department of Transport and Planning"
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
  thecolab.source_url: "https://opendata.transport.vic.gov.au/dataset/3f4e292e-7f8a-4ffe-831f-1953be0fe448/resource/8af7737c-5c9e-4022-aa98-911aa04370a7/download/gtfs.zip"
  thecolab.allowed_domains: "opendata.transport.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victorian train and tram timetables

Run from the skill folder with Python 3.10+, time zone data and the repository library.

```bash
python3 scripts/cli.py stops --mode metro Jordanville --format geojson
python3 scripts/cli.py departures --mode metro 10117 --json
python3 scripts/cli.py departures --mode vline 20314 --json
python3 scripts/cli.py departures --mode tram 10311 --json
```

- Choose `metro` for Melbourne metropolitan trains, `vline` for regional
  trains or `tram` for Melbourne trams. Search by name fragment or exact
  boarding stop ID. Check the boarding point, platform and direction.
  A station may have several platforms or a replacement bus stop. Use the
  **stop_id** in the same mode for departures. A null platform is unknown.
- The optional stops filter `--bbox west,south,east,north` uses local
  point containment including boundaries. GeoJSON uses WGS84 longitude
  then latitude.
- Give the stop, route, headsign, scheduled time, service date and source.
  Departures cover one service day. Use `--date YYYY-MM-DD` to override
  today in Australia/Melbourne (AEST or AEDT). Hours 24 and above extend
  into the next day. Check the preceding service date for early morning calls.
  Pickup types 2 and 3 require contacting the operator or driver respectively.
- Preserve wheelchair flags separately. `wheelchair_boarding` describes
  stop access and `wheelchair_accessible` describes the trip. Code 1
  indicates accessible, 2 inaccessible and 0 or null unknown at that level.
  These flags cannot establish an accessible journey or current lift status.
  No live delays, cancellations, coaches or general bus timetables.

Credit the Victorian Department of Transport and Planning. The
[GTFS schedule](https://opendata.transport.vic.gov.au/dataset/gtfs-schedule)
and trimmed fixtures are used under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI filters and
reformats schedules. See [source notes](references/source-notes.md).
