---
name: nz-swimming-meets
description: "Find Swimming New Zealand national meet dates, venues and event links by competition, place or day, including Junior Festival and secondary school swimming. No local meets, entries or results."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Swimming New Zealand"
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
  thecolab.source_url: "https://www.swimmingnz.org/events-calendar"
  thecolab.allowed_domains: "www.swimmingnz.org"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Swimming New Zealand national meets

Run from this directory with Python 3.10+ and network access.

```sh
python3 scripts/cli.py --date 2027-03-06
python3 scripts/cli.py --search "Short Course" --json
```

Omit both filters to read the whole national calendar, including past events.
Search matches part of a competition or venue as listed, ignoring case and
macrons. A day in YYYY-MM-DD includes every meet spanning that day in
Pacific/Auckland. Combine filters to narrow the results.

Cite the calendar and event link, venue, inclusive dates and UTC retrieval
time. Report returned versus total entries and any skipped item numbers.
When a section is blank, totals cover visible cards only. Report the partial
calendar warning. A miss on a partial calendar exits 6. A calendar without any verifiable meets exits 6.
The latest listed end date among readable entries is `latest_data`.
The page has no update timestamp. If `past_only` is true, only past meets
could be verified. No event status, session times, qualifying criteria,
local club programme or entry availability is established.

[Swimming New Zealand website terms](https://www.swimmingnz.org/_files/ugd/ec0271_db85a3d04ccb4490a384d8e028c9bb5b.pdf)
require express permission for reproduction from Swimming NZ or the
copyright holder. Member regions and clubs may share content under
section 2.3. Under-18s need parent or guardian involvement.
See [source notes](references/source-notes.md).
