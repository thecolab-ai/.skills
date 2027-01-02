---
name: wellington-cable-car
description: "Look up Wellington Cable Car fares and ordinary operating hours in New Zealand. Returns adult, child, concession, infant, family and SuperGold ticket prices, schedule text and the operator’s holiday timetable link when listed. Excludes real-time departures, date-specific holiday hours, member prices and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.place: "wellington"
  thecolab.category: "transport"
  thecolab.source_owner: "Wellington Cable Car Limited"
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
  thecolab.source_url: "https://www.wellingtoncablecar.co.nz/timetable-fares"
  thecolab.allowed_domains: "www.wellingtoncablecar.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Wellington Cable Car visitor fares and ordinary timetable

Run from the skill folder. Each command reads the public page once.

```bash
python3 scripts/cli.py fares --json
python3 scripts/cli.py fares --group supergold
python3 scripts/cli.py hours --json
```

- `fares` gives visitor prices in NZD. Optionally select `one-way`, `return`,
  `family` or `supergold`. Keep qualifiers such as “From”, ages, time windows,
  ticket box restrictions and the relevant `meta.conditions` with each fare.
  Excludes group bookings, multi-trip and membership cards.
- `hours` gives ordinary hours in Pacific/Auckland time (NZST or NZDT).
  Read `meta.notice`, `meta.timetable_links` and `meta.schedule` first.
  Quote exceptions alongside the table. The CLI does not read linked PDFs
  or confirm service for a specific date. A missing banner does not confirm
  normal operation.
- [Timetable & Fares](https://www.wellingtoncablecar.co.nz/timetable-fares)
  has no table update date. Report the retrieval time in UTC and unknown
  freshness. The footer states © Copyright 2025, Wellington Cable Car Limited,
  all rights reserved. No open reuse licence is stated.
  [Conditions of Carriage](https://www.wellingtoncablecar.co.nz/privacy-policy)
  apply to travel.

See [source notes](references/source-notes.md) for parsing and tests.
