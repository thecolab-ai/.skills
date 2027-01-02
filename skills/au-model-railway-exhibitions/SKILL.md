---
name: au-model-railway-exhibitions
description: "Check the Australian Model Railway Magazine diary for model train exhibitions and expos by town, venue, state or month. Returns listed dates and opening hours when printed. Excludes conventions, sale days, bookings and live event status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Australian Model Railway Magazine"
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
  thecolab.source_url: "https://australianmodelrailwaymagazine.com.au/diary.php"
  thecolab.allowed_domains: "australianmodelrailwaymagazine.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian model railway exhibitions

Read Exhibitions & Expos from the [AMRM diary](https://australianmodelrailwaymagazine.com.au/diary.php).
The site may time out on cloud servers. Try a home connection.

```bash
python3 skills/au-model-railway-exhibitions/scripts/cli.py
python3 skills/au-model-railway-exhibitions/scripts/cli.py --state VIC --month 2027-03 --json
python3 skills/au-model-railway-exhibitions/scripts/cli.py --town Canberra --json
python3 skills/au-model-railway-exhibitions/scripts/cli.py --venue "Dee Why" --json
```

- Combine a state or territory abbreviation, calendar month and case-insensitive
  town fragment. `--town` uses the heading, which may name a nearby city.
  Use `--venue` for fragments of a printed venue or its address. Both
  ignore accents, quotes and dash styles. A match can omit part of the address.
  Give `unknown_venues` for towns whose venue could not be identified.
- Give the town, venue, state, inclusive dates and general opening hours in venue
  local time. Null means unknown. This omits special sessions, prices,
  contacts, conventions and sales. It cannot confirm operation or changes.
- Include the diary update month, retrieval time (UTC), source URL and
  copyright notice. Report matches, total listings before filtering, any
  skips and unknown hours. Past dates may remain. One page, no paging.

[SCR Publications terms](https://australianmodelrailwaymagazine.com.au/terms.php)
allow personal, non-commercial display and printing with copyright intact.
Do not reproduce, transmit, publish or circulate material to others without
prior express written consent. MIT applies to the code. See
[source notes](references/source-notes.md).
