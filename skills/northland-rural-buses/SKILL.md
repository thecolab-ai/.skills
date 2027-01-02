---
name: northland-rural-buses
description: "Look up rural Northland bus timetables in New Zealand from BusLink, including operating days, approximate stop times and return runs for Far North, Hokianga, Mid North, Bream Bay and Hikurangi Link. No live arrivals, date-specific service confirmation, fares or trip planning."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.category: "transport"
  thecolab.source_owner: "Northland Regional Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.buslink.co.nz/bus-services"
  thecolab.allowed_domains: "www.buslink.co.nz, www.nrc.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northland Rural Buses

Choose one service from the table. Names also accept macrons and spaces
in place of hyphens. From this skill folder run, for example,

```bash
python3 scripts/cli.py bream-bay
python3 scripts/cli.py mid-north-2 --json
python3 scripts/cli.py mangonui --json
```

| Service | Area |
| --- | --- |
| `hikurangi` | Whangārei loop via Te Kamo and Hikurangi |
| `bream-bay` | Kaiwaka, Mangawhai, Waipū, Ruakākā and Whangārei |
| `hokianga` | Omapere/Opononi to Kaikohe via Rawene Junction |
| `mid-north-2` | Kaikohe to Kerikeri and Waipapa via Okaihau |
| `mid-north-3` | Kaikohe to Waipapa via Paihia and Waitangi |
| `mangonui`, `ahipara`, `pukenui` | Separate services to Kaitaia |
| `kaitaia` | Kaitaia town loops |

- Return the operating days and period with each approximate 12-hour clock time
  (Pacific/Auckland). Keep stop order, request conditions, notices and warnings.
  A heading may contradict the departure and arrival rows. Report conflicts
  as unknown and never repair an apparent typo or assign midnight to 12:00.
- Include relevant route, hail-and-ride and alternate pickup conditions
  from `meta.notes`. An on-request location may have no listed time.
  When `meta.partial` is true, report skipped stop counts (`meta.skipped`)
  and each run's `skipped_stops` by name and original row. Include any
  `meta.far_north.skipped_notices` separately. Never substitute the next
  stop for an unreadable departure or arrival.
- These are undated recurring tables. Service on a given date is unknown.
  Far North results include published feature notices under `meta.far_north`.
  Quote relevant exceptions with their own dates and link. Never assume
  that an absent or old notice confirms normal service.
- Include the URL and UTC retrieval time. Counts cover every run and stop
  row on one route page, including repeated stops. No live updates, booking,
  CityLink or SchoolLink. See [source notes](references/source-notes.md).

© [Northland Regional Council](https://www.nrc.govt.nz/). Under the
[BusLink copyright terms](https://www.buslink.co.nz/copyright), NZ government
and local government agencies and non-commercial organisations may reproduce
material accurately in context, acknowledging the source and copyright and
displaying [https://www.nrc.govt.nz/](https://www.nrc.govt.nz/) as a live link.
Commercial organisations, businesses and trade organisations require permission.
Protected marks and third-party documents may have separate restrictions.
MIT covers the code.
