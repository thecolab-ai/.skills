---
name: karratha-airport-flights
description: "Check Karratha Airport (KTA) arrivals and departures in Western Australia. Read posted flight numbers, cities, scheduled and estimated times, status and gates. Excludes real-time tracking and booking."
license: MIT
compatibility: "Requires Python 3.10+ and network access and Perth time zone data"
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.place: "karratha"
  thecolab.category: "transport"
  thecolab.source_owner: "City of Karratha"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://airport.karratha.wa.gov.au/"
  thecolab.allowed_domains: "airport.karratha.wa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Karratha Airport flight board

Read the City of Karratha's [airport homepage](https://airport.karratha.wa.gov.au/).
The [airport services page](https://airport.karratha.wa.gov.au/airport-services)
directs passengers there for flight information.

```bash
python3 skills/karratha-airport-flights/scripts/cli.py arrivals --json
python3 skills/karratha-airport-flights/scripts/cli.py departures --flight GD221
```

- Select arrivals or departures. Optionally filter by the exact published
  flight number ignoring case and spaces. Routes vary by day. No match
  cannot establish a cancellation.
- Use day/month as printed. No year or separate estimate date shown.
  Times assumed local AWST (UTC+8 year-round). A blank status, gate or
  estimate is unknown. A time in the estimate column remains an estimate.
- Cite source and UTC retrieval time. The homepage and separate flight
  information page can disagree. No board update time is published.
  Report a snapshot with unknown freshness and coverage.
- Both tables appear on one page. Report total matches and direction
  count. Invalid input or no match on a board with flights exits 2. A board
  with no rows exits 6, because the airport shows no notice that would confirm it. Missing zone exits 3, blocked or limited 4, network failure 5 and changed board 6. Report any age warning.

The airport links the [City privacy statement](https://karratha.wa.gov.au/privacy).
No open licence or commercial reuse grant found for the flight board.
See [source notes](references/source-notes.md).

The airport’s robots.txt excludes search paths. The flight tables are on its homepage.
