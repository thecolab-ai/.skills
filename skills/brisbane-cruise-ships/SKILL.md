---
name: brisbane-cruise-ships
description: "Look up scheduled cruise ship arrivals and departures at Brisbane International Cruise Terminal in Queensland, Australia, by arrival month or ship name. Includes planned local berth times and call type. Excludes freight, live vessel tracking and booking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "transport"
  thecolab.source_owner: "Port of Brisbane Pty Ltd"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.portbris.com.au/en/operations-and-trade/shipping-schedule"
  thecolab.allowed_domains: "www.portbris.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane cruise ship schedule

Use `scripts/cli.py` for one **arrival month** at Brisbane International
Cruise Terminal (BICT), Pinkenba. The default is the current Brisbane month,
including earlier calls in that month. Optionally supply the full published
ship name, ignoring case.

```bash
python3 skills/brisbane-cruise-ships/scripts/cli.py --month 2026-12
python3 skills/brisbane-cruise-ships/scripts/cli.py --month 2026-12 --ship "Carnival Encounter" --json
```

- Report arrivals and departures as **scheduled, subject to change**. The
  [port schedule](https://www.portbris.com.au/en/operations-and-trade/shipping-schedule)
  gives dates and four-digit clock times without offsets. The CLI interprets
  them as local AEST (UTC+10 all year). Past entries do not establish actual
  movements. A departure may be on a later date.
- JSON `results` contains ship, arrival, departure, wharf and call type.
  `meta.total` counts the matches in one file with no paging.
  `last_listed_arrival` is the schedule horizon. The source gives no update
  timestamp or guarantee of coverage. Retrieval time is UTC.
- Exit 2 means invalid input or no matching scheduled call. Treat absence as
  unknown. Blocks exit 4, network failures 5 and changed or expired data 6.
- [Port of Brisbane terms](https://www.portbris.com.au/disclaimer) reserve
  copyright to Port of Brisbane Pty Ltd and require prior written permission
  for uses including reproduction, publication, storage in a retrieval system
  or transmission. Use only as permitted. No licence for redistribution or
  commercial reuse is assumed.

See [source notes](references/source-notes.md) for parsing and test details.
