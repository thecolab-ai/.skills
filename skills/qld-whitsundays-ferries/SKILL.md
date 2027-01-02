---
name: qld-whitsundays-ferries
description: "Queensland, Australia Cruise Whitsundays Resort Connections ferry timetable between Airlie Beach, Shute Harbour, Daydream Island and Hamilton Island Marina or Airport. Includes arrival times, intermediate stops and restrictions. Excludes live status, availability and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access and Brisbane time zone data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "transport"
  thecolab.source_owner: "Cruise Whitsundays"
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
  thecolab.source_url: "https://www.cruisewhitsundays.com/island-transfers-timetable/current/"
  thecolab.allowed_domains: "www.cruisewhitsundays.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Cruise Whitsundays ferry times

Read the [Resort Connections timetable](https://www.cruisewhitsundays.com/island-transfers-timetable/current/).
One request reads both directions of every group. Leave at least 10 seconds
between requests as indicated by the site's crawl delay.

```bash
python3 skills/qld-whitsundays-ferries/scripts/cli.py airlie-hamilton
python3 skills/qld-whitsundays-ferries/scripts/cli.py shute --json
python3 skills/qld-whitsundays-ferries/scripts/cli.py --json
```

- Omit the group for all tables. Select `airlie-hamilton`, `airlie-daydream`,
  `daydream-hamilton`, `airport` or `shute` for one group.
  `shute` also returns both airport tables because their notes contain
  the separate Shute Harbour airport times.
- Read each direction, column heading, route and note together. Airport
  tables have intermediate Daydream Island times. Keep Hamilton Island
  Marina distinct from the airport jetty. Include flight, holiday home,
  advance booking and day visit restrictions where listed.
- Quote the URL, UTC retrieval time, page modification and timetable
  valid-from date (`latest_data`). Times are AEST (UTC+10). No end date,
  operating-day guarantee, live delays, connection checks or bookings.
  The publisher can change times. Check age warnings.
- Counts refer to tables on one unpaged document. Each `row_count`
  excludes notes. Unknown input exits 2, missing time zone 3, blocked
  or limited 4, network failure 5 and changed or incomplete grids 6.

[Booking conditions](https://www.cruisewhitsundays.com/terms-conditions/)
cover journeys and changes. Copyright © Journey Beyond. No open licence
or commercial reuse grant found. See [source notes](references/source-notes.md).
