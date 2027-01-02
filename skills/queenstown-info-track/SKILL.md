---
name: queenstown-info-track
description: "Check Info & Track shuttle times and adult and child fares in New Zealand from Queenstown, Glenorchy, Routeburn Shelter, Rees, Dart and other track ends. Includes change markers and timetable validity. No bookings or confirmation for a travel date."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago"
  thecolab.place: "queenstown-lakes"
  thecolab.category: "transport"
  thecolab.source_owner: "Info & Track (Nomad Adventures Limited)"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.infotrack.co.nz/timetable/"
  thecolab.allowed_domains: "www.infotrack.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queenstown Info Track

Read the [Info & Track timetable](https://www.infotrack.co.nz/timetable/)
from this skill directory.

```sh
python3 scripts/cli.py --from Queenstown --to Routeburn
python3 scripts/cli.py --from Rees --json
python3 scripts/cli.py --json
```

Filter by any case-insensitive part of the published departure or arrival
point. Omit both filters to see all directions. Some places appear as
destinations only. Do not infer the reverse journey.

- Give the direction and original departure–arrival pairs in local
  New Zealand time (Pacific/Auckland). Each service column is separate.
  A dash means no time printed in that column.
- Quote the caret legend and preserve stopover text. A marked trip may
  require a change of vehicle. Never construct a connection.
- Quote the fare pair in NZD, adult first then child. No age definition,
  seat availability or date-specific operating days in this table.
- Include the source URL, validity end date, retrieval time (UTC), number
  returned, verified and total route rows. Report skipped rows or tables
  and any partial flag. No guarantee a service runs on a given day.

The [operator's terms](https://www.infotrack.co.nz/terms-and-conditions/)
allow cancellation due to road or weather conditions. No open licence
or commercial reuse grant identified. MIT covers the code.
See [source notes](references/source-notes.md).
