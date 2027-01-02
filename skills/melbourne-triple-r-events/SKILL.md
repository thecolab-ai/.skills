---
name: melbourne-triple-r-events
description: "Search Melbourne, Australia's Triple R Gig Guide, Arts Diary and community events by date, calendar, venue or title. Read When and Where for a listed event. No booking, live availability or guarantee a show runs every day of a date range."
license: MIT
compatibility: "Requires Python 3.10+ with Australia/Melbourne timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Triple R Broadcasters Ltd"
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
  thecolab.source_url: "https://www.rrr.org.au/events"
  thecolab.allowed_domains: "www.rrr.org.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne Triple R events

Read the [Triple R events calendar](https://www.rrr.org.au/events) by Melbourne date. With no filters get all verified cards for that day. Combine title, venue and calendar filters. Each matches part of the printed label, ignoring case, accents, quotes and dash styles. Use `--calendar` for Gig Guide, Arts Diary, Community Events or RRR Presents. Missing venue means unknown. A venue search only covers names printed on the cards.

```sh
python3 scripts/cli.py 2026-11-28 --title "Is That Garage"
python3 scripts/cli.py 2026-12-05 --calendar "Arts Diary"
python3 scripts/cli.py 2026-12-31 --venue Northcote
python3 scripts/cli.py 2026-12-31 --event a-bizarro-nye --json
```

For details pass the exact slug from the card URL on the same calendar date. Return the When and Where labels together. Times are assumed Australia/Melbourne local including daylight saving. The start of an event may differ from a set time. A date range alone cannot confirm a session on a given day. No ticket, price, cancellation or accessibility checks.

Include the event links, calendar, printed dates, matches out of total cards and UTC retrieval time. `meta.latest_data` is the calendar date confirmed by the page. Historical listings have `past_date` set. There is no publication timestamp or independent total. The CLI follows up to five pages. `paging_finished` confirms page coverage only.

If `meta.partial` is true, report the verified matches and flag `skipped_count` unreadable cards by slug or by page and card number in `skipped`. The `total` includes those cards. A search with no verified match on a partial calendar exits 6 because a skipped card could match. A verified empty day succeeds. Exit 2 covers invalid filters and misses on a populated calendar, 4 blocked or rate limited, 5 fetch failure and 6 unverified results, including conflicting dates or incomplete paging.

[Triple R's disclaimer](https://www.rrr.org.au/about-us/disclaimer) disclaims accuracy and completeness. No open licence or commercial reuse grant found. Credit Triple R Broadcasters Ltd and check permission before republication. See [source notes](references/source-notes.md).
