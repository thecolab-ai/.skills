---
name: bendigo-shows
description: "Browse Bendigo Venues & Events in Victoria, Australia by keyword or programme page. Returns listed show and exhibition date ranges, venues and event links including The Capital and Ulumbarra Theatre. No performance times, prices or bookings."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Melbourne time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "bendigo"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Bendigo Venues & Events, City of Greater Bendigo"
  thecolab.source_type: "official"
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
  thecolab.source_url: "https://www.bendigoregion.com.au/arts-culture-theatres/whats-on"
  thecolab.allowed_domains: "www.bendigoregion.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bendigo shows and exhibitions

Browse the [Bendigo Venues & Events programme](https://www.bendigoregion.com.au/arts-culture-theatres/whats-on).
This site refuses some cloud servers. Run it from a home connection.

```sh
python3 scripts/cli.py --keyword Motown
python3 scripts/cli.py --page 2 --json
```

With no arguments, read the first programme page. Use the site’s keyword
search for a show or topic. It can match text outside the title. Do not send
personal details. Page numbers start at 1. After a confirmed empty search
the skill may try one alternative spelling for punctuation or accents.
Use `applied_keyword` when following `next_page`.

- Report title, venue, printed dates in Australia/Melbourne local time,
  programme URL, event link and UTC retrieval time. The site gives event
  dates but no listing update date. Report any past listings.
  Include `venue_url` when the listing links to a venue.
- A date range may contain gaps or separate sessions. Check the linked
  event for times or changes. No ticketing, availability or price checks.
- One invocation reads one page. Report `returned`, `page` and `pages`.
  With multiple pages `partial` stays true, `paging_complete` is false and
  `total` is unknown, even when the last page has no next link. Report
  `skipped_count` and the affected listings if any cards failed verification.
- Exit 2 means invalid input or a page past the end, 3 missing time zone data, 4 blocked
  or limited, 5 unavailable and 6 changed or inconsistent programme.

© Bendigo Venues & Events, City of Greater Bendigo. The [disclaimer](https://www.bendigoregion.com.au/arts-culture-theatres/disclaimer)
notes that information can change without notice. The [terms](https://www.bendigoregion.com.au/arts-culture-theatres/terms-and-conditions)
cover ticketing and membership. No open licence found. Credit the operator
and check permission before reuse. See [source notes](references/source-notes.md).

A verified first page with no shows, including a keyword search, exits 0.
