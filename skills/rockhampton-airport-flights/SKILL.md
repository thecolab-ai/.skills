---
name: rockhampton-airport-flights
description: "Check Rockhampton Airport (ROK) arrivals and departures in Queensland, Australia by flight number or airport code. Shows the board's scheduled and estimated times and listed status. No actual times, codeshares, gates or historical timetable."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "Rockhampton Airport"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.rockhamptonairport.com.au/"
  thecolab.allowed_domains: "www.rockhamptonairport.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Rockhampton Airport flights

Read the public [ROK board](https://www.rockhamptonairport.com.au/).
Requires Python 3.10+ and Australia/Brisbane time zone data.

```bash
python3 skills/rockhampton-airport-flights/scripts/cli.py arrivals --json
python3 skills/rockhampton-airport-flights/scripts/cli.py departures --airport MKY
```

- Select arrivals or departures. Optionally supply an exact `--flight`
  number including prefix or an exact `--airport` code, case insensitive.
  Both must match when combined. Flights change daily and examples can
  stop matching.
- Report the airline, flight number, origin for arrivals or destination
  for departures, scheduled time, estimated time and listed status.
  Use Rockhampton local time (AEST, UTC+10 year-round). Estimates may
  equal schedules. Neither confirms an actual arrival or departure.
  Null means unknown.
- Give the source link and UTC retrieval time. `latest_data` is the latest
  scheduled date among matches. The refresh time and coverage window
  are unknown. This is a partial snapshot. `total` counts matches among
  `board_total` listed rows in the selected direction, including skipped
  rows in that denominator. The board is unpaged.
- Report `meta.warning`. Across both directions, `skipped_count` counts
  unverified rows and `skipped_rows` lists their one-based positions
  within each direction, excluding the heading.
- Invalid input or a clear no match exits 2, missing time zone 3, blocked
  or limited 4, network failure 5, stale dates or unverifiable data 6.
  No verified match with skipped rows in the requested direction exits 6.

[Rockhampton Airport](https://www.rockhamptonairport.com.au/) claims
copyright in its site footer. No open licence or commercial reuse grant
found. See [source notes](references/source-notes.md).
