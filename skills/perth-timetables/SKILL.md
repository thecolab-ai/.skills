---
name: perth-timetables
description: "Find Perth, Western Australia bus stops, train platforms and ferry jetties and read scheduled departures by stop and service day. Includes holiday timetable exceptions. No live predictions or journey planning."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.place: "perth"
  thecolab.category: "transport"
  thecolab.source_owner: "Western Australian Government"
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
  thecolab.source_url: "https://www.transperth.wa.gov.au/TimetablePDFs/GoogleTransit/Production/google_transit.zip"
  thecolab.allowed_domains: "www.transperth.wa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Perth public transport timetables

Run from the skill folder with Python 3.10+ and the repository library.

```bash
python3 scripts/cli.py stops "Perth Underground" --format geojson
python3 scripts/cli.py departures 99601 --json
```

Search by name fragment or exact stop code. Check mode, platform, jetty or
street and use the returned **stop_id** for departures. A parent station can
have multiple platforms. The optional `--bbox west,south,east,north` filters
stops locally by point containment including boundaries. GeoJSON coordinates
are WGS84 longitude then latitude.

Give the stop, service date, time, route name or number, trip headsign,
approximation flag and source. Route types 2, 3 and 4 mean rail, bus and
ferry. Departures cover one whole service day. Use `--date YYYY-MM-DD` to
override today's date in Australia/Perth (AWST, UTC+08:00 year-round).
Hours 24 and above extend into the next day. Check the preceding service
day for early morning calls too. Pickup types 2 and 3 require contacting
the operator or driver respectively. No live predictions or assurance
that a service will run. A missing match cannot establish a cancellation.

**This data is available free of charge from www.transperth.wa.gov.au**.
Include that notice when sharing data or incorporating it into another
product. The [Spatial Data Access licence](https://www.transperth.wa.gov.au/About/Spatial-Data-Access)
allows limited, revocable use, reproduction and redistribution of downloads.
It prohibits associating the authority's trademarks and copyrighted
materials with the data. The data is supplied as is without warranties.
The MIT licence covers code. See [source notes](references/source-notes.md).
