---
name: melbourne-comedy-republic
description: "Find Australian live comedy at Comedy Republic in Melbourne by show title or date. See listed local start times and session prices including Citizens labels. No ticket availability check, sales or lineup guarantee."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Comedy Republic"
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
  thecolab.source_url: "https://www.comedyrepublic.com.au/whats-on/"
  thecolab.allowed_domains: "www.comedyrepublic.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Comedy Republic, Melbourne

Read the [dated calendar](https://www.comedyrepublic.com.au/whats-on/) from this skill folder.

```sh
python3 scripts/cli.py
python3 scripts/cli.py --search "Main Stage" --json
```

- Optionally add `--date YYYY-MM-DD` for one Melbourne day. Search matches
  a case-insensitive substring in the show title. Both filters can be used
  together. The calendar has a limited range. A miss cannot establish a
  closure or a cancellation.
- Report the session date, time as printed (Australia/Melbourne, including
  daylight saving), details, AUD price label and session URL. Cite the
  calendar day (`latest_data`) and UTC retrieval time. The page supplies
  no update time and may include shows already over.
- Keep Citizens qualifications with the price. A null price means unknown.
  The [venue terms](https://www.comedyrepublic.com.au/terms/) limit free
  and discounted member tickets to advance bookings subject to availability.
  Free tickets are excluded during Melbourne International Comedy Festival.
  The listings cannot confirm availability, fees, lineups or the final price.
- Report the number returned, unfiltered total and skips. Partial means
  some sessions could not be verified. A calendar with no sessions listed
  exits 6, because the venue does not say that there are none. Exit 2 means invalid input or no match in a fully
  read calendar (6 if skipped sessions could match), 4 blocked or limited, 5 network failure and 6 changed
  or future-dated calendars. Report the age warning for old calendars.

The terms cover exchange, entry, membership and privacy. No open licence
or grant of commercial reuse identified. MIT applies to the code.
See [source notes](references/source-notes.md).
