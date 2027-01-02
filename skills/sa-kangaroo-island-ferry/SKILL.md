---
name: sa-kangaroo-island-ferry
description: "Look up the standard Kangaroo Island ferry timetable in South Australia for Cape Jervis and Penneshaw, with departure frequencies, coach connection markers, check-in lead time and crossing duration. No date-specific trips, live service status, seats or prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.category: "transport"
  thecolab.source_owner: "SeaLink Kangaroo Island"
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
  thecolab.source_url: "https://www.sealink.com.au/kangaroo-island/timetable/"
  thecolab.allowed_domains: "www.sealink.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Kangaroo Island ferry timetable

Read the [standard SeaLink timetable](https://www.sealink.com.au/kangaroo-island/timetable/)
for departures from one terminal. Use `cape-jervis` towards Kangaroo Island
and `penneshaw` towards the mainland.

```bash
python3 skills/sa-kangaroo-island-ferry/scripts/cli.py cape-jervis
python3 skills/sa-kangaroo-island-ferry/scripts/cli.py penneshaw --json
```

- Report local Australia/Adelaide times (ACST or ACDT) and frequency
  together. A coach mark means SeaLink lists a connection. An unmarked
  sailing has no indication either way. Check-in is a minimum lead time
  in minutes. The crossing duration in minutes is approximate.
- Give the timetable start date (`meta.latest_data`), source URL and
  UTC retrieval time. No end date or refresh time is supplied.
  `total` is the full unpaged standard table for that origin.
- Include the warning. These are recurring times only. The separate
  [visitor fares page](https://www.sealink.com.au/kangaroo-island/sealink-kangaroo-island-ferry-service-fares/)
  mentions a Christmas Day exclusion but dates the prices to 31 March
  2026. Specific sailings are unconfirmed, including holidays.
- Exit 2 means invalid input, 3 missing time zone data, 4 blocked or rate
  limited, 5 network failure and 6 changed or incomplete data.

[SeaLink terms and conditions](https://www.sealink.com.au/kangaroo-island/terms-and-conditions/)
cover carriage. The footer states copyright © 2026 Kelsian Group Limited.
No open licence or commercial reuse grant was found.
See [source notes](references/source-notes.md).
