---
name: stewart-island-ferry
description: "Read RealNZ’s published Stewart Island ferry schedules between Bluff and Oban, New Zealand. Includes dated departure lists, exceptions, terminal locations, check-in deadlines and luggage allowance. No confirmed sailings, fares or bookings."
license: MIT
compatibility: "Requires Python 3.10+, Pacific/Auckland zone data and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "southland"
  thecolab.category: "transport"
  thecolab.source_owner: "RealNZ"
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
  thecolab.source_url: "https://www.realnz.com/en/experiences/transport/stewart-island-ferry-services/"
  thecolab.allowed_domains: "www.realnz.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Stewart Island ferry

Read the [RealNZ passenger ferry page](https://www.realnz.com/en/experiences/transport/stewart-island-ferry-services/)
from this directory. Choose the **departure** port. Omit `--port` for both
directions. Both commands accept `--json`.

```bash
python3 scripts/cli.py --port Bluff
python3 scripts/cli.py --port Oban --json
```

- Report the printed date heading, departure terminal, Pacific/Auckland
  local times (NZST or NZDT), source link and UTC retrieval time.
  Include the timetable notes, especially the Christmas Day exception.
  The timetable is indicative. Individual departures, changes, seats and
  dates of operation remain unknown.
- Keep the lists separate. Never combine times from different periods or
  apply the older list to a later period. Only an explicit “Valid until”
  date establishes an end. A null expiry flag means no end date was given.
  `latest_data` is the latest “From” heading. No update date is supplied.
- Use `ferry_check_in` for the ferry-specific check-in and gate closure
  rules. Preserve the prior arrangement condition on excess baggage.
  Extra cargo space, fees and availability are outside this lookup.
- Counts refer to port and period combinations on one page. No booking
  calendar, prices, reservations or vehicle transport lookup.

[RealNZ terms](https://www.realnz.com/en/terms-conditions/) provide the site
as is and allow information to change without notice. No open licence or
commercial reuse permission was identified. Credit RealNZ and link to
the page. See [source notes](references/source-notes.md).
