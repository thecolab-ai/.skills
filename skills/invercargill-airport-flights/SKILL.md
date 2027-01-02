---
name: invercargill-airport-flights
description: "Read the Air New Zealand flight board at Invercargill Airport (IVC), New Zealand. Look up arrivals, departures, codeshares, displayed time changes, status and gates by flight number or other airport. Undated snapshot only. Excludes Stewart Island Flights, timetables and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "southland"
  thecolab.place: "invercargill"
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
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Invercargill Airport flights

Run from the skill folder. Each call reads both Air New Zealand tables from
[Invercargill Airport](https://invercargillairport.co.nz/flight-information/).

```sh
python3 scripts/cli.py --json
python3 scripts/cli.py --direction arrivals
python3 scripts/cli.py --direction arrivals --airport Christchurch --json
python3 scripts/cli.py --direction departures --json
```

- Use `--flight NZ698` or `--flight "QF 8614"` for an exact flight or
  codeshare match. Include the airline code. A space or dash after the code
  and leading zeroes are optional. Flight numbers vary with the board.
- Use `--airport` for the displayed origin or destination name. Text
  matching ignores case, macrons and quotes and treats dashes as spaces.
- Quote the displayed time, gate, status text, source and UTC retrieval
  time. Always say the board is undated and freshness is unknown. The
  airport gives no service date or update time for these tables. Treat
  times as local (Pacific/Auckland, NZST or NZDT). Do not assign a day
  or infer whether a single time is scheduled or revised. When the airport
  crosses out a time, report `time_revised` and identify `time_struck` as
  crossed out. Neither establishes the actual arrival or departure time.
- These are the flights shown, with no assurance of full-day coverage.
  A missing flight does not establish a cancellation. Blank fields are
  unknown. For counts, errors and fixture checks see [source notes](references/source-notes.md).

The airport links its [privacy policy](https://invercargillairport.co.nz/wp-content/uploads/privacy-policy-2021.pdf).
No specific flight data reuse terms or open licence were found on the board.

Only an explicit “No more flights scheduled.” can confirm an empty direction. If a table is blank, readable matches from the other direction remain available. Check `unknown_directions` and the note before quoting counts. A lookup with no match that includes an unverified direction exits 6.
