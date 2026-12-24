---
name: perth-festival
description: "Australian event details from Perth Festival’s 2027 season. Look up dates and screening exceptions, venue, access icons, Auslan and tactile session notes, ticket labels and warnings by programme URL keyword. Excludes booking, live availability and inferred session lists."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "events-and-media"
  thecolab.source_owner: "Perth Festival"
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
  thecolab.source_url: "https://www.perthfestival.com.au/sitemap.xml"
  thecolab.allowed_domains: "www.perthfestival.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Perth Festival 2027 season

Find programme links in the [festival sitemap](https://www.perthfestival.com.au/sitemap.xml), then read a published event page.

```sh
python3 scripts/cli.py --search "the avalanches"
python3 scripts/cli.py --event rohtko
python3 scripts/cli.py --event wishful-thinking --json
```

Search checks every space-separated fragment against the URL slug, ignoring case. Use a quoted asterisk to list all season URLs. Results may include past events, venues and series. Give `--event` one exact slug from the index. Detail lookup requires consistent event metadata and date, ticket and venue panels. A series overview can meet those checks. Quote its dates as series coverage. Missing matches and incomplete or conflicting pages are errors.

Use the visible Dates & Times lines for screening exceptions, times and duration. Perth uses AWST (UTC+8) year-round. The date span is an event range, including possible gaps. The 2027 season includes late 2026 screenings. Keep door times distinct from start times, and include the past-date flag where applicable.

Report the page labels, AUD ticket text, ticket notes, location, access icon labels, access sessions and notes together. A missing label means unknown. An icon alone cannot establish that a service applies at every session. Check the linked page for changes. No seat or ticket availability checks.

JSON gives total indexed season URLs, returned count, per-page modification time from the sitemap, newest modification among matches (`latest_data`), UTC retrieval time and source links. [Perth Festival](https://www.perthfestival.com.au/terms-conditions) holds copyright. No open licence or commercial reuse grant found. Check permission for reuse. MIT covers code only. See [source notes](references/source-notes.md).
