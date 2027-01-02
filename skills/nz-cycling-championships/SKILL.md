---
name: nz-cycling-championships
description: "Look up national cycling championships and series dates in New Zealand. Search road, track, MTB, BMX and other Cycling NZ listings including TBC dates and event links. Excludes results, club calendars and entries."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Cycling New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.cyclingnewzealand.nz/national-events-and-results/"
  thecolab.allowed_domains: "www.cyclingnewzealand.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Cycling NZ national dates

Run from the skill folder with Python 3.10+ and network access.

~~~bash
python3 scripts/cli.py --search BMX
python3 scripts/cli.py --search Road --json
~~~

Omit the search for every national listing. Search is a substring of the
printed name, ignoring case, macrons and dash style. Mountain bike or
mountain biking matches MTB, NZ matches New Zealand, cyclo-cross matches
cyclocross and “and” matches “&”.
Only the [national index](https://www.cyclingnewzealand.nz/national-events-and-results/)
is read. A link can cover several events. Keep each name and date label
together, including every round, TBC and any missing year. The year of
another event or the copyright year cannot supply a missing date.

Report the index URL, event link, UTC retrieval time, returned and total
counts, skipped cards and all caveats. Dates are NZ calendar labels
(Pacific/Auckland), without start times. Index update date unknown.
Older events may remain and dates may change. Check event pages before
relying on them. No entries, results or affiliated club calendars.

Invalid inputs and no match exit 2. Blocked requests exit 4, network
failures 5 and unverifiable listings 6.

The index displays a copyright notice. No public reuse licence found.
Check with Cycling New Zealand before redistributing material. See
[source notes](references/source-notes.md).
