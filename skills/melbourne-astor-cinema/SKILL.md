---
name: melbourne-astor-cinema
description: "Check Astor Theatre cinema sessions in St Kilda, Melbourne, Australia by film title or local date. Shows advertised times and programme durations. No ticket prices, seat availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Melbourne timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "The Astor Theatre"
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
  thecolab.source_url: "https://www.astortheatre.net.au/?feed=astor-calendar"
  thecolab.allowed_domains: "www.astortheatre.net.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# The Astor Theatre, St Kilda

From the skill folder, read the [cinema calendar](https://www.astortheatre.net.au/calendar).
This site can time out from cloud servers. Use a home connection.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --json
```

- Default coverage is all advertised start dates from today in Melbourne,
  including earlier shows today. Use `--date YYYY-MM-DD` for one date.
  Combine with `--title` for a case-insensitive substring of the programme.
  Punctuation matters. Unknown titles and empty dates give an error.
- Keep the numeric UTC offset (Australia/Melbourne, AEST or AEDT).
  Report each programme as listed, including double features and marathons.
  Durations use ISO 8601. PT138M means 138 minutes, PT5H means five hours.
  Individual film times within a programme are unknown.
- The subscription is a single unpaged file. Report returned and listed
  counts, feed dates, source links and UTC retrieval time. The latest data
  date is the last session date. The calendar lacks a reliable update
  timestamp. Gaps do not establish that the cinema is closed.

Credit The Astor Theatre. Its [website](https://www.astortheatre.net.au/)
links the public iCalendar subscription. No reuse licence or commercial
permission was stated there or in the feed. Confirm before republication.

See [source notes](references/source-notes.md).
