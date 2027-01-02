---
name: nsw-on-demand-transport
description: "Look up New South Wales, Australia On Demand public transport routes, operators, hub stops, zones, trip wheelchair access, booking contacts, service windows and advance notice by service date. Covers the NSW GTFS-Flex feed only. No bookings, availability or address matching."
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
  thecolab.source_url: "https://opendata.transport.nsw.gov.au/data/dataset/a5ecd906-ce73-484c-8cea-fa6fecfe368e/resource/e25092cc-67a1-469c-b57a-20793c259486/download/ondemand_gtfsflex.zip"
  thecolab.allowed_domains: "opendata.transport.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW On Demand transport

Run from the skill folder with Python 3.10+, time zone data and the repository library.

```bash
python3 scripts/cli.py --area Narrabeen --json
python3 scripts/cli.py --operator Keoride --json
python3 scripts/cli.py --route D22 --date 2026-12-23 --json
python3 scripts/cli.py --route D200 --date 2026-12-25
```

- Search by exact route code or part of a trip, route, named zone or hub
  stop name. Use `--operator` for part of an agency name. Area and operator
  searches ignore accents and apostrophes and treat other punctuation as spaces.
  Filters combine. Omit all filters to list the day. Dates must
  be within the current feed. Replace example dates as the timetable rolls.
  Default is today in Australia/Sydney (AEST or AEDT).
- Report the service date, operator, direction and **both endpoint windows**.
  Hours above 23 extend into the next day. Preserve unusual bounds such
  as 00:00 and 26:59 and equal start and end times as published. These
  are service windows. They do not predict pickup time or confirm availability.
  Counts refer to published trip records, not vehicles or actual rides.
- Report `wheelchair_accessible` for the trip. Code 1 means the vehicle can
  accommodate at least one wheelchair user, 2 means it cannot and 0 or
  null means unknown. Stop accessibility and actual availability remain unknown.
- Include the booking phone number when published, the operator
  information link and **all booking messages** with
  minimum and maximum notice in minutes. A missing maximum is unknown.
  A zero minimum can appear alongside a day-before cutoff. Quote both
  and leave any conflict unresolved. Pickup and drop-off code 2 means
  the feed specifies calling the operator to arrange travel.
- No booking, fares or address eligibility check. Area names do not
  establish whether an address is served. A known selection can have
  no scheduled windows on a covered day. An unknown selection exits 2.
  Report any skipped records by count and identifier. Conventional timetables are in `nsw-public-transport`.

Credit [Transport for NSW](https://opendata.transport.nsw.gov.au/data/dataset/on-demand-timetables-gtfs).
The [data licence](https://opendata.transport.nsw.gov.au/datalicence) is
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI and
trimmed fixture select and reformat the data. See [source notes](references/source-notes.md).

Transport for NSW robots.txt excludes /search/ and /search? and permits the direct dataset requests used here.
