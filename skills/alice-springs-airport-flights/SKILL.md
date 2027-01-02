---
name: alice-springs-airport-flights
description: "Check Alice Springs Airport (ASP) arrivals and departures in the Northern Territory, Australia. Returns listed flights, codeshares, routes, gates, estimates and status for the rolling board. Excludes historical tracking, bookings and fares."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.place: "alice-springs"
  thecolab.category: "transport"
  thecolab.source_owner: "Alice Springs Airport"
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
  thecolab.source_url: "https://www.alicespringsairport.com.au/traveller/flights/arrivals"
  thecolab.allowed_domains: "www.alicespringsairport.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Alice Springs Airport flights

Use `scripts/cli.py` for one read of the public
[arrivals](https://www.alicespringsairport.com.au/traveller/flights/arrivals)
or [departures](https://www.alicespringsairport.com.au/traveller/flights/departures)
board. Use `--flight` with the full flight number including airline prefix
(spaces and dashes are accepted), or `--date YYYY-MM-DD` for a local scheduled date. Both
filters can be combined.

```bash
python3 skills/alice-springs-airport-flights/scripts/cli.py departures --json
python3 skills/alice-springs-airport-flights/scripts/cli.py arrivals --flight "NZ 7601"
```

- Report the listed flight and codeshares together. A flight can recur.
  Missing codeshares mean none listed. Preserve all locations in source order. Keep the date with every time,
  especially for overnight delays. Alice Springs uses ACST (UTC+09:30) year-round.
- Give `terminal`, baggage `carousel` and `aircraft_type` as listed in the feed. A missing value is unknown. Include any skipped rows from `meta.warning`, counted in `meta.skipped_count` and identified in `meta.skipped`.
- Use `public_status` literally. A blank status, gate or estimate means
  unknown. Do not infer punctuality from equal estimates and schedules.
- JSON `meta.latest_data` is the airport feed date. The exact refresh time
  is unknown. Report the feed window and UTC retrieval time. `total`
  counts all matches from one unpaged rolling snapshot. Coverage is partial.
  No match means unknown.
- Exit 2 indicates invalid input or no match, 4 blocking or rate limiting,
  5 network failure and 6 future or malformed data.

[Alice Springs Airport](https://www.alicespringsairport.com.au/traveller/flights/arrivals)
states © Alice Springs Airport. No open licence
or commercial reuse grant was found. See [source notes](references/source-notes.md).

The airport’s robots.txt excludes /search/, which this flight feed does not use.

A valid board listing no flights in the requested direction exits 0 with empty results. Flight status remains unknown.
