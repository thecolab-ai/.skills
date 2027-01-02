---
name: avalon-airport-flights
description: "Check Avalon Airport (AVV) arrivals and departures near Geelong, Victoria, Australia. Returns listed cities, scheduled times, the airport’s Actual column and status by flight number. Excludes Melbourne Tullamarine, fares and confirmed tracking."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Melbourne time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "avalon"
  thecolab.category: "transport"
  thecolab.source_owner: "Avalon Airport Pty Ltd"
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
  thecolab.source_url: "https://avalonairport.com.au/flights/flight-schedule/"
  thecolab.allowed_domains: "avalonairport.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Avalon Airport flight schedule

Use the [Avalon arrivals and departures board](https://avalonairport.com.au/flights/flight-schedule/)
for a snapshot of listed flights. The page can serve different cached
copies with conflicting times and statuses. **Always report that freshness
is unknown.** Do not present these as confirmed live movements.

```bash
python3 skills/avalon-airport-flights/scripts/cli.py arrivals --json
python3 skills/avalon-airport-flights/scripts/cli.py departures --flight JQ49
```

- Optionally filter by exact flight number including airline prefix. Return
  every match with its date. The city is the origin for arrivals and
  destination for departures. Some locations appear as codes.
- Quote the Scheduled and Actual columns as printed. Even future flights
  have Actual entries. Only quote the explicit status, with blanks unknown.
  Times are assumed local to Avalon (Australia/Melbourne, AEST or AEDT).
  The source omits year, offset and last update. Preserve day and month.
- Include the URL, UTC retrieval time, `scheduled_dates` and warning.
  `board_total` counts the direction and `total` the matches on one unpaged
  view. The window is partial. An absent flight has unknown status.
- A board with no rows in the direction asked exits 6. The airport shows no
  notice that would confirm there are no flights. Exit 2 means invalid input or no match on a listed
  board, 3 missing time zone data, 4 blocked
  or rate limited, 5 network failure and 6 unavailable or changed schedule.

[Avalon Airport Pty Ltd](https://avalonairport.com.au/flights/flight-schedule/)
claims copyright. No open licence or commercial reuse grant found. Its
disclaimer says third parties supply the data, accuracy is not guaranteed,
information can change and travellers should check with their airline.
See [source notes](references/source-notes.md).

Avalon Airport robots.txt asks for at least three seconds between requests, including parking queries.
