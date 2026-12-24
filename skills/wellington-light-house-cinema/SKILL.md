---
name: wellington-light-house-cinema
description: "Find New Zealand film session times and screens at Light House Cinema Cuba, Petone and Pāuatahanui in the Wellington region by date and film. No ticket availability, prices or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "events-and-media"
  thecolab.source_owner: "Light House Cinema"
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
  thecolab.source_url: "https://www.lighthousecinema.co.nz/schedule"
  thecolab.allowed_domains: "www.lighthousecinema.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Wellington Light House Cinema

Run inside this skill for a Wellington region venue's published programme.

```sh
python3 scripts/cli.py petone --json
python3 scripts/cli.py cuba
python3 scripts/cli.py pauatahanui --json
```

Choose one venue. Add `--date YYYY-MM-DD` for another day from today through
the end of the venue's current schedule grid. Add `--film TEXT` for a
case-insensitive substring of the listed title. Dates default to today in
Pacific/Auckland. Starts include earlier sessions that day and carry the
local UTC offset. Check the [venue schedule](https://www.lighthousecinema.co.nz/schedule)
again before travelling.

JSON gives film, start and screen. Metadata includes venue, source URL,
UTC retrieval, requested programme date (`latest_data`), final grid date,
readable sessions on the day before filtering, returned count and paging completeness
for this single grid. Report any warning and the grid-wide skipped count.
A time may appear without a booking link. Neither format confirms availability. Publication date is unknown. A future programme may
change or be incomplete. Excludes later weeks, other venues, ticket or seat
availability, prices and bookings. No matches or a blank day is an error,
never evidence of closure or a sellout. Invalid inputs and no matches exit
2, blocked or rate limited 4, network failures 5 and changed grids or missing current dates 6.

[Light House Cinema terms of use](https://www.lighthousecinema.co.nz/policy-pages/terms-of-use)
require express written permission to reproduce published material and warn
that information may be incomplete. Limit use to factual lookups. The code
licence grants no rights over the site. See [source notes](references/source-notes.md).
