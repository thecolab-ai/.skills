---
name: nz-originair
description: "Read Originair’s New Zealand weekly flight timetable by origin, destination or day, including Christchurch, Westport, Nelson, Wellington, Blenheim and Palmerston North. No live status, date-specific operation, fares or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury,west-coast,nelson,wellington,marlborough,manawatu-whanganui"
  thecolab.category: "transport"
  thecolab.source_owner: "Originair"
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
  thecolab.source_url: "https://originair.co.nz/flight-info/flight-schedule/"
  thecolab.allowed_domains: "originair.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# Nz Originair

Read the [Originair timetable](https://originair.co.nz/flight-info/flight-schedule/)
from this directory. Omit filters to list all published directions.

```bash
python3 scripts/cli.py --from Westport
python3 scripts/cli.py --to Blenheim --day Wednesday --json
```

Combine `--from`, `--to` and `--day` with full place and weekday
names in any case. Quote multiword names such as "Palmerston North".
Use `--json` with any lookup.

- Keep both endpoints, the day label and all time labels on each row.
  Use Pacific/Auckland time. Include the period when given. A grouped
  weekday row counts once even when it gives two times. Counts refer
  to matching rows and all day rows in the schedule.
- Quote the source URL, UTC retrieval time and airline caveat. This
  timetable is a guide. Demand and holidays can change the service.
  There is no general effective date. Westport's start label gives
  no year. Blenheim–Wellington dates are approximate. Report any past
  season warning. A missing warning never confirms operation.
- No live status, specific-date departures, arrival times, fares,
  availability or bookings. A failed match means service is unknown.

© Originair, All Rights Reserved. Its [terms and conditions](https://originair.co.nz/flying-with-us/terms-and-conditions/)
cover travel, changes and cancellations. No open licence found. Check
with Originair before reuse. See [source notes](references/source-notes.md).
