---
name: au-cocos-ferry
description: "Look up Australia's Cocos (Keeling) Islands weekly ferry timetable between Home, West and Direction Islands, one-way fares, West Island jetty bus and public holiday notes. Visitor Centre web tables only. No live service status or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Cocos Keeling Islands Visitor Centre"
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
  thecolab.source_url: "https://cocoskeelingislands.com.au/what-to-know-before-you-come/ferry-timetable/"
  thecolab.allowed_domains: "cocoskeelingislands.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Cocos (Keeling) Islands ferry timetable

Read the Visitor Centre's [weekly timetable](https://cocoskeelingislands.com.au/what-to-know-before-you-come/ferry-timetable/).
Omit the day to see all web tables or give a full English weekday.

```sh
python3 scripts/cli.py
python3 scripts/cli.py --day Thursday --json
```

Keep each row with its table heading. Some Direction Island legs repeat
the ordinary timetable. Do not count them as extra sailings or infer
connections. Times are local (Indian/Cocos, UTC+06:30). Preserve the
source's spelling, including dots in times. Prices are one way in AUD
(the bus uses the same dollar sign without repeating AUD).

Include the fares, bus and holiday notes and warnings from `meta`.
The linked PDF has listed Saturday legs missing from the web tables.
Return its link with results. This skill reads only the web tables.
A day with no published web rows exits 2, and one with only unreadable
rows exits 6. Neither means no service. Operation on any specific
date is unknown. No live departures, arrival times, trip planning or booking.

`latest_data` is the page modification timestamp. The service period is
unknown. `partial` refers to skipped web rows, listed in `skipped_rows`.
Counts are table rows, not distinct sailings. Exit 2 for invalid input,
4 for blocking or rate limits, 5 for network failure and 6 for changed data.

© Cocos Keeling Islands. No open licence identified on the timetable
or in the [privacy policy](https://cocoskeelingislands.com.au/privacy-policy/).
See [source notes](references/source-notes.md) for coverage.
