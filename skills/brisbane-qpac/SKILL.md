---
name: brisbane-qpac
description: "Search Queensland Performing Arts Centre (QPAC) in Brisbane, Australia for concerts, musicals, tours and Digital Stage listings. Returns season dates, venues, accessibility labels and links by keyword or page. No session calendar, prices or ticket availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Queensland Performing Arts Trust"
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
  thecolab.source_url: "https://www.qpac.com.au/whats-on/"
  thecolab.allowed_domains: "www.qpac.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# What's on at QPAC

Read one page of the [Brisbane programme](https://www.qpac.com.au/whats-on/)
from this skill directory. Omit the keyword to browse all categories.

```bash
python3 scripts/cli.py ballet
python3 scripts/cli.py orchestra --page 2 --json
python3 scripts/cli.py --page 1 --json
```

- The CLI tries the original keyword first. Only after an explicit zero
  does it retry with accents folded, quotes removed and dashes treated as spaces.
  QPAC chooses matches, including keywords outside the visible title.
  The card description can explain a match.
  Report the page number, returned count and source total. Only a
  single-page search without skipped cards has `paging_complete` true. Later pages can overlap
  or skip shows as results change.
- Quote `when` as printed in Brisbane local time (AEST, UTC+10). It can
  be a season, a single time, a label such as “Now Playing” or unknown.
  Digital Stage is online. Access icons apply to a season and may refer
  to past performances. Absence of an icon leaves access unknown.
- The index has no update date. Cite the show link and UTC retrieval
  time. Check individual listings for changes. No ticket, session or
  seat availability checks.
- If `meta.skipped_count` is present, report the partial result and the
  skipped entries in `meta.skipped`. Source totals include skipped records.

© Queensland Performing Arts Trust. The site reserves all rights.
[Ticket terms](https://www.qpac.com.au/about/corporate-information/ticket-terms-and-conditions/)
cover ticketing. No open licence for listings was found. See
[source notes](references/source-notes.md).
