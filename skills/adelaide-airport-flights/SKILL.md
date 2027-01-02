---
name: adelaide-airport-flights
description: "Check Adelaide Airport (ADL), South Australia, for published arrivals, departures, flight numbers, cities, gates, scheduled and estimated times and status labels. Covers yesterday through tomorrow, without booking or tracking aircraft."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.place: "adelaide"
  thecolab.category: "transport"
  thecolab.source_owner: "Adelaide Airport Ltd"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://adelaideairport.com.au/flight-information/"
  thecolab.allowed_domains: "adelaideairport.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Adelaide Airport flight board

Use the [ADL flight board](https://adelaideairport.com.au/flight-information/)
for one direction, service type and airport calendar day at a time.

```sh
python3 scripts/cli.py arrivals domestic --city Melbourne
python3 scripts/cli.py departures international --flight "EK 441" --json
python3 scripts/cli.py arrivals international --day tomorrow --json
```

Choose `arrivals` or `departures`, then `domestic` or `international`.
Use `--day yesterday`, `today` (default) or `tomorrow`. Match one full
flight number including airline code (spaces ignored), or match the exact
other endpoint city or airport code. Searches ignore case and exclude via
stops. Omit filters for the full selected board. A flight may be absent
on some days or listed under another flight number.

Report the board date, direction, service type, source, UTC retrieval time
and AAL credit with the result. Clock times lack offsets. Assume Adelaide
local time (ACST UTC+09:30 or ACDT UTC+10:30 in daylight saving). Keep
dates on estimates that cross midnight. Preserve cancellations even with
an estimate. Estimates do not establish actual times or operation.
A blank status or gate is unknown. Always check changes with the airline.

JSON `meta.latest_data` is the board date, not an update timestamp.
`total` counts rows in one unpaged response before filtering. The airport
publishes no independent overall count. `results` includes the displayed
status label and any via city. Exit 2 means invalid input or no match, 3
missing time zone data, 4 blocked or throttled, 5 unavailable and 6 a stale,
unverified or changed board. A board with no flights at all also exits 6,
because the airport gives no reason for it. Some cloud requests are blocked. Try a home connection if
refused. See [source notes](references/source-notes.md).

[Adelaide Airport Ltd copyright](https://adelaideairport.com.au/terms/copyright/)
permits reproduction for personal, educational or therapeutic use with full
acknowledgement of Adelaide Airport Ltd (AAL). Commercial use requires
prior written consent. Its [disclaimer](https://adelaideairport.com.au/terms/disclaimer/)
does not guarantee completeness, currency or accuracy.
