---
name: nz-chess-events
description: "Find chess tournaments on the New Zealand Chess Federation calendar by name, venue, category or date. Returns advertised date ranges, time labels and event links on the first public page only. No round times, results or entries."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "New Zealand Chess Federation"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://compete.newzealandchess.co.nz/"
  thecolab.allowed_domains: "compete.newzealandchess.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ chess tournaments

Search the [NZ Chess Federation calendar](https://compete.newzealandchess.co.nz/).
Run from the repository root.

```sh
python3 skills/nz-chess-events/scripts/cli.py --on 2027-01-25
python3 skills/nz-chess-events/scripts/cli.py --search Napier --json
python3 skills/nz-chess-events/scripts/cli.py --on 2027-02-27 --search Rapid --json
```

- Omit filters for the visible list. Combine a title, venue or category
  fragment with an inclusive date. Search ignores case, macrons, quotes
  and dash styles, and matches Mt with Mount. Try `--search "Grand Prix"`.
  `categories` lists the publisher's tags. Missing tags do not establish
  ineligibility for a series. An event without an end date
  matches only its printed start date. Missing dates and times stay unknown.
- Quote the printed range and link. Times are assumed local to the venue
  (Pacific/Auckland for mainland New Zealand). The site gives no zone.
  A multi-day span does not establish daily play or round times.
- Report the first-page limit and visible and matched counts. Pagination
  is disabled and the full total is unknown. A missing match says nothing
  about further events. The visible count includes skipped cards. Give
  `skipped_count` and `skipped` for any unreadable or duplicate cards.
  Preserve the partial warning, source URL and UTC
  retrieval time. The latest event date is not a last-update timestamp.
- [NZCF policies](https://www.newzealandchess.co.nz/about/policies-1)
  and the calendar show no explicit licence for data reuse. Credit NZCF.
  [robots.txt](https://compete.newzealandchess.co.nz/robots.txt) requests
  a 10-second crawl delay. Space lookups accordingly. See
  [source notes](references/source-notes.md).
