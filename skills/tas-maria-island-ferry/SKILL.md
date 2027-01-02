---
name: tas-maria-island-ferry
description: "Look up published ferry times between Triabunna and Maria Island in Tasmania, Australia. Includes summer and winter exceptions and same-day or overnight return fares. No live sailings, availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.category: "transport"
  thecolab.source_owner: "Encounter Maria Island"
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
  thecolab.source_url: "https://encountermaria.com.au/timetable-pricing-luggage-check/"
  thecolab.allowed_domains: "encountermaria.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Maria Island ferry

Read Encounter Maria Island's published [schedule](https://encountermaria.com.au/timetable-pricing-luggage-check/)
or [fares](https://encountermaria.com.au/fares/) in one public request per command.

```sh
python3 skills/tas-maria-island-ferry/scripts/cli.py timetable
python3 skills/tas-maria-island-ferry/scripts/cli.py fares --json
```

- `timetable` lists both directions. Each row gives the **destination**, months, day exceptions and local departures in 24-hour time (Australia/Hobart, AEST or AEDT). Keep the exceptions with each row. Sailings depend on demand and safe conditions.
- `fares` lists same-day and overnight return passenger prices in AUD with eligibility conditions. A parks pass is required separately. Luggage charges and additional services are outside scope.

Either command accepts `--json`. In `meta`, `latest_data` is the page modification timestamp and `retrieved_at` is UTC. Neither establishes current validity. Counts refer to season/direction or ticket groups. These pages cannot confirm a particular sailing, seat availability or disruptions. No booking or account access.

Under [the operator's terms](https://encountermaria.com.au/terms-and-conditions/), Encounter Maria Island owns the intellectual property unless otherwise credited. Use or reproduction of protected material requires written permission from Encounter Tasmania. Ticket resale, promotion and other commercial use require prior consent. See [source notes](references/source-notes.md).

Encounter Maria Island robots.txt excludes /search/, which this lookup avoids.
