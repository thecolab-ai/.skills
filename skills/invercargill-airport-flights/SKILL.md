---
name: invercargill-airport-flights
description: "Read the Air New Zealand flight board at Invercargill Airport (IVC), New Zealand. Look up arrivals, departures, codeshares, displayed times, status and gates by flight number. Undated snapshot only. Excludes Stewart Island Flights, timetables and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "Invercargill Airport"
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
  thecolab.source_url: "https://invercargillairport.co.nz/flight-information/"
  thecolab.allowed_domains: "invercargillairport.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Invercargill Airport flights

Run from the skill folder. Each call reads both Air New Zealand tables from
[Invercargill Airport](https://invercargillairport.co.nz/flight-information/).

```sh
python3 scripts/cli.py --json
python3 scripts/cli.py --direction arrivals
python3 scripts/cli.py --direction departures --json
```

- Use `--flight NZ698` or `--flight "QF 8614"` for an exact flight or
  codeshare match. Include the airline code. Spaces, case and leading
  zeroes do not matter. Flight numbers vary with the board.
- Quote the displayed time, gate, status text, source and UTC retrieval
  time. Always say the board is undated and freshness is unknown. The
  airport gives no service date or update time for these tables. Treat
  times as local (Pacific/Auckland, NZST or NZDT). Do not assign a day
  or infer whether a displayed time is scheduled or revised.
- These are the flights shown, with no assurance of full-day coverage.
  A missing flight does not establish a cancellation. Blank fields are
  unknown. For counts, errors and fixture checks see [source notes](references/source-notes.md).

The airport links its [privacy policy](https://invercargillairport.co.nz/wp-content/uploads/privacy-policy-2021.pdf).
No specific flight data reuse terms or open licence were found on the board.

An explicit “No more flights scheduled” can give zero rows. The note identifies these tables and any unreadable rows excluded from counts.
