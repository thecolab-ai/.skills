---
name: au-skybus-timetables
description: "Read SkyBus airport bus timetables in Victoria and Tasmania, Australia. Get published times at each stop by route, weekday and direction for Melbourne, Avalon, Hobart and Launceston. No live tracking, date-specific journey planning, fares or bookings."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "vic,tas"
  thecolab.category: "transport"
  thecolab.source_owner: "SkyBus"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.skybus.com.au/timetables/"
  thecolab.allowed_domains: "www.skybus.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# SkyBus airport timetables

Run from the skill folder with Python 3.10+ and network access.

```sh
python3 scripts/cli.py sunshine to Wed
python3 scripts/cli.py melbourne from Sun --json
python3 scripts/cli.py hobart to Thu --json
```

- Pick a route from `melbourne` (City Express), `avalon`, `eastern`,
  `peninsula`, `sunshine`, `hobart` or `launceston`. Use `to` or `from`
  relative to the airport and a weekday label from Mon through Sun.
  Full names such as `"Melbourne City Express"` and `Sunday` also work.
- Read a run across the stop columns. In JSON, match each key in
  `times` to `meta.stops` for pickup or drop-off, name and stop number.
  Times are local 24-hour clock values in Australia/Melbourne or
  Australia/Hobart, including daylight saving when applicable. Times
  around midnight have no guaranteed calendar date. A blank string
  (— in text) means no published time for that stop on that run.
  Never infer a pickup or drop-off there.
- Include applicable notes on holiday schedules, stop changes, request
  stops and validity. Preserve conflicting dates as uncertain. Never
  infer availability on a specific date. Only the standard weekday
  selections on the main timetable are read. `meta.upcoming_timetables`
  links to separately published schedules when available.
- Cite the source URL, weekday, any valid-until date and UTC retrieval
  time. There is no feed update timestamp. Give returned and total run
  counts and identify skipped runs for partial answers.

[SkyBus terms of use](https://www.skybus.com.au/terms-of-use/) incorporate
the ticketing conditions and privacy statement and disclaim reliance on
site information. No open licence identified. MIT applies to the code.
See [source notes](references/source-notes.md).
