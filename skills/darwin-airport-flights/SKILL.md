---
name: darwin-airport-flights
description: "Check Darwin International Airport (DRW) flight arrivals and departures in the Northern Territory, Australia. Returns scheduled and estimated times, routes, gates, terminals, baggage carousels, scheduled boarding times, codeshares and any status published on the rolling board. Excludes historical tracking, bookings and fares."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.place: "darwin"
  thecolab.category: "transport"
  thecolab.source_owner: "Darwin International Airport"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.darwinairport.com.au/arrivals/live-arrivals-board"
  thecolab.allowed_domains: "www.darwinairport.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Darwin Airport flights

Use `scripts/cli.py` for one read of the public
[arrivals](https://www.darwinairport.com.au/arrivals/live-arrivals-board)
or [departures](https://www.darwinairport.com.au/departures/live-departures-board)
board. Use `--flight` with the full flight number including airline prefix
or codeshare. Spaces, dashes and leading zeroes in the numeric part are
optional. Combine with `--date YYYY-MM-DD` for a local scheduled date and
`--location` for a fragment of any listed stop, including intermediate stops.

```bash
python3 skills/darwin-airport-flights/scripts/cli.py departures --json
python3 skills/darwin-airport-flights/scripts/cli.py arrivals --flight SQ6572
python3 skills/darwin-airport-flights/scripts/cli.py departures --location Cairns --json
```

- Report the listed flight and codeshares together. A flight can recur.
  Preserve all locations in source order. Keep the date with every time,
  especially for overnight delays. Darwin uses ACST (UTC+09:30) year-round.
- Report `terminal`, `carousel` and `scheduled_boarding_time` when supplied.
  Scheduled boarding does not establish actual boarding. Null means unknown.
  Relay warnings about unreadable fields alongside the remaining flight details.
- Use `public_status` literally. A blank or null status, gate or estimate means
  unknown. Do not infer punctuality from equal estimates and schedules.
- JSON `meta.latest_data` is the airport feed date. The exact refresh time
  is unknown. Report the feed window and UTC retrieval time. `total`
  counts all matches from one unpaged rolling snapshot. Coverage is partial.
  No match means unknown. Report any skipped row numbers and incomplete
  codeshare warnings. Null codeshares mean unknown.
- Exit 2 indicates invalid input or a confirmed filter miss in a populated direction, 4 blocking or rate limiting,
  5 network failure and 6 malformed or future data. A verified empty direction or board exits 0 with a warning. Report a stale window as a dated snapshot only.

[Darwin International Airport](https://www.darwinairport.com.au/arrivals/live-arrivals-board)
states © Airport Development Group, all rights reserved. No open licence
or commercial reuse grant was found. See [source notes](references/source-notes.md).

Darwin Airport robots.txt excludes /search/ and leaves the flights endpoint accessible.
