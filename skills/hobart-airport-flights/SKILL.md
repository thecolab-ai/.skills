---
name: hobart-airport-flights
description: "Look up Hobart Airport (HBA) flight arrivals and departures in Tasmania, Australia, by date, flight number or codeshare. Returns listed status, delays, cancellations, gates, baggage carousels and estimates. Rolling board only, no historical flight tracking, fares or bookings."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Hobart timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.place: "hobart"
  thecolab.category: "transport"
  thecolab.source_owner: "Hobart International Airport"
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
  thecolab.source_url: "https://hobartairport.com.au/travellers/timetable/"
  thecolab.allowed_domains: "hobartairport.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hobart Airport flight board

Use `scripts/cli.py` for one read of the [airport timetable](https://hobartairport.com.au/travellers/timetable/).
Choose arrivals or departures. Add `--flight` with a full flight number
including the airline prefix (spaces and dashes are optional), or
`--date YYYY-MM-DD` for a specific scheduled date in Tasmania. Combine
with `--port` for the listed city name and `--status` for a published
status such as Cancelled. Both match the whole label ignoring case,
accents and typographic punctuation.

```bash
python3 skills/hobart-airport-flights/scripts/cli.py departures --json
python3 skills/hobart-airport-flights/scripts/cli.py arrivals --flight QF5699
python3 skills/hobart-airport-flights/scripts/cli.py departures --port Auckland --json
```

- The feed is a rolling window. It may omit earlier flights today and
  include several days ahead. A flight or codeshare may recur on multiple
  dates. Report the date with every time, retaining Hobart's AEST or AEDT
  offset. `port` is the origin of an arrival or destination of a departure.
- Report `public_status` literally. Nulls mean unknown. An estimate equal
  to the scheduled time does not establish punctuality. Estimates remain
  estimates even for a flight marked Landed or Departed.
- JSON `meta.latest_data` is the source refresh time. Retrieval time is UTC.
  `total` counts matching board rows. The feed has no paging.
  `same_flight_time_rows` counts entries with the same direction, flight
  number and scheduled timestamp before filtering. Where they disagree,
  `differing_fields` lists the affected fields even when a filter hides
  one entry. Report the disagreement and check the same flight and date
  without status or port filters before describing either entry.
  Report the coverage warning, including any skipped rows and flight
  numbers. No match means unknown, including for codeshares.
- An empty direction on a dated board exits 0 with a warning. Exit 2 indicates invalid input or no local match, 3 missing time zone data,
  4 blocking or rate limiting, 5 network failure and 6 malformed data. Report warnings for historical boards or refreshes over 15 minutes old.

[Hobart Airport's disclaimer](https://hobartairport.com.au/disclaimer/)
describes information as subject to change and disclaims responsibility for
accuracy and currency. No open licence or commercial reuse grant was found.
See [source notes](references/source-notes.md) for parsing and test details.

Robots.txt excludes /search/ and does not disallow the timetable feed.
