---
name: nsw-public-transport
description: "Find New South Wales, Australia boarding stops and scheduled train, metro, light rail, ferry and bus departures in Sydney and regional NSW. Check published timetable notes by service date. No live predictions or journey planning."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "Transport for NSW"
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
  thecolab.source_url: "https://opendata.transport.nsw.gov.au/data/dataset/d1f68d4f-b778-44df-9823-cf2fa922e47f/resource/67974f14-01bf-47b7-bfa5-c7f2f8a950ca/download/full_greater_sydney_gtfs_static_0.zip"
  thecolab.allowed_domains: "opendata.transport.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW public transport timetables

Run from the skill folder with Python 3.10+, time zone data and the repository library.

```bash
python3 scripts/cli.py stops "Manly, Wharf" --format geojson
python3 scripts/cli.py departures 20951 --json
python3 scripts/cli.py departures 2067142 --json
```

- Find boarding points by name fragment, exact stop ID or parent station ID.
  For example, `stops 200060` lists Central Station's boarding points.
  Platform, wharf, bay and stand numbers match whole numbers. Add
  `--number-prefix` to include longer numbers starting with the same digits.
  Names ignore accents and
  apostrophes and treat other punctuation as spaces. Check the wharf,
  platform and direction before using the **stop_id** for departures. The
  optional stops filter `--bbox west,south,east,north` uses local point
  containment, boundaries included. GeoJSON uses WGS84 longitude then latitude.
- Departures cover one service day. Override today with `--date YYYY-MM-DD`.
  Use Australia/Sydney time (AEST or AEDT), including for interstate calls
  in this feed. Hours 24 and above extend into the next day. Check the
  previous service date for early morning calls.
- Report the scheduled time, service date, stop, network, route, headsign
  and source. Prefer the stop headsign where supplied. Preserve **trip and
  stop notes**, including gate closing times.
  Label approximate calls and frequency-based services. Pickup type 2
  requires contacting the operator and 3 requires coordination with the driver.
  Identify school and temporary services by their published network labels.
- Report wheelchair flags separately for stop boarding and trip accessibility.
  Code 1 indicates accessible, 2 inaccessible and 0 or null unknown at that
  level. Report partial-result warnings and the skipped record count.
  These cannot establish an accessible journey or current lift status.
- Coverage varies by operator and date. No live delays, cancellations or
  guarantee of service. The departure query reads about 60 MB and can take
  a minute. A missing result leaves availability unknown.

Credit [Transport for NSW](https://opendata.transport.nsw.gov.au/data/dataset/timetables-complete-gtfs).
The [data licence](https://opendata.transport.nsw.gov.au/datalicence) is
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI and
trimmed fixture select and reformat the data. See [source notes](references/source-notes.md).

Transport for NSW robots.txt excludes /search/ and /search? and permits the direct dataset requests used here.
