---
name: qld-magnetic-island-ferry
description: "Look up SeaLink ferry departures between Townsville and Magnetic Island in Queensland, Australia. Returns the standard weekly timetable and separate holiday and event departure tables. No vehicle ferry, service status, ticket prices or trip planning."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "transport"
  thecolab.source_owner: "SeaLink Magnetic Island"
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
  thecolab.source_url: "https://www.sealink.com.au/magnetic-island/ferry-information/timetable/"
  thecolab.allowed_domains: "www.sealink.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Townsville and Magnetic Island ferry departures

Use the [SeaLink passenger ferry timetable](https://www.sealink.com.au/magnetic-island/ferry-information/timetable/)
for the standard weekly pattern and the separate holiday and event tables.

```bash
python3 skills/qld-magnetic-island-ferry/scripts/cli.py standard
python3 skills/qld-magnetic-island-ferry/scripts/cli.py special --json
```

- Both columns are **departures** in Queensland AEST (UTC+10 all year).
  Keep each day range or event heading with its times. Never turn a
  pair into a journey duration or use these times for vehicle ferries.
- In the standard table, starred services may not operate on public
  holidays. Read the separate special tables for holiday questions.
  Retain missing years, evening-only labels and any after-midnight
  markers. The HTML does not explain the event asterisks.
- Quote the source URL and UTC retrieval time. The page has no update
  date. The timetables can change without notice. Specific service dates
  and current applicability are unconfirmed.
- `total` counts all listed pairs in the selected section of one unpaged
  document. Exit 2 indicates unknown input, 4 blocked or rate limited,
  5 network failure and 6 changed or unavailable tables.

[SeaLink terms and conditions](https://www.sealink.com.au/magnetic-island/terms-and-conditions/)
cover travel. Copyright © 2026 Kelsian Group Limited.
No open licence or commercial reuse grant was found.
See [source notes](references/source-notes.md).
