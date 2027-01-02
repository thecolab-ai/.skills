---
name: au-auslan-events
description: "Find Australian shows, tours and events on Auslan Stage Left’s accessibility calendar by date, state, title or venue. Look up a listed event’s time, address and published access note. No confirmation of interpreter, tickets or availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Auslan Stage Left"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://auslanstageleft.com.au/upcoming-shows/"
  thecolab.allowed_domains: "auslanstageleft.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auslan Stage Left events

Search [Upcoming Events](https://auslanstageleft.com.au/upcoming-shows/)
from this skill folder.

```sh
python3 scripts/cli.py --json
python3 scripts/cli.py --state nsw
```

- The default reads the national list. Use `--state` with act, nsw, nt,
  qld, sa, tas, vic or wa for the publisher's corresponding list. Excludes
  the past events archive and separate New Zealand calendar.
- Add `--search TEXT` for part of a title or location and `--date YYYY-MM-DD`
  for a day in a printed range, including either endpoint. A span does
  not establish continuous access or a performance on every day.
- To read one event's time and address, pass its `event` identifier to
  `--event`. Use `address` for the detail page's printed location when available.
  Preserve the detail page's `time_label` as printed. Null means unknown.
  Assume venue local time, including local daylight saving where applicable.
  The calendar gives no explicit zone or overall update time.
- Give the title, dates, venue, any leading listing label and event link.
  Include `access_note` when present. For example, interpretation might
  cover opening speeches. A missing note tells us nothing about scope.
  The upcoming list can lag. `date_passed` compares the end date with the
  range of local dates in the Australian states and territories (UTC+8
  through UTC+11). Null means the answer could depend on the venue's
  local date. False can include a performance that ended earlier today.
- Include the source URL, UTC retrieval time, returned and total counts
  and skips. An explicit “No Shows” in the calendar succeeds. No match
  after skips exits 6. Exit 2 means invalid input or no match in a
  populated calendar. Exit 4 is denied or limited access, 5 a network error and 6
  unverifiable data. An omitted or absent listing is inconclusive.

A calendar entry cannot guarantee interpreter attendance, access on every
date, seating or ticket availability. Confirm arrangements with the venue.

© Auslan Stage Left, some rights reserved. The [terms page](https://auslanstageleft.com.au/terms-and-conditions/)
says “COMING SOON”. No open licence or commercial reuse grant identified.
See [source notes](references/source-notes.md).
