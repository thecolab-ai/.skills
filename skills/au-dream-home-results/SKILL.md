---
name: au-dream-home-results
description: "Read Australian Dream Home Art Union (formerly RSL Art Union) prize home results. Look up a recent main draw date, winning number or open label. Excludes bonus results, ticket checking and purchases."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "RSL Queensland"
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
  thecolab.source_url: "https://www.dreamhomeartunion.com.au/winners"
  thecolab.allowed_domains: "www.dreamhomeartunion.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Dream Home Art Union results

Read the recent [winners pages](https://www.dreamhomeartunion.com.au/winners)
for the Australian prize home lottery formerly called RSL Art Union.
Run from this directory.

```sh
python3 scripts/cli.py --json
python3 scripts/cli.py
```

Add `--draw NUMBER` for one listed main draw. This is the draw identifier,
not a ticket number. No bonus or VIP results, ticket validation, purchases,
winner locations or historical archive.

- Give the draw number, title, draw date (Queensland calendar,
  Australia/Brisbane, UTC+10 year-round), `draw_label` and `winning_number` exactly as a string.
  A null number means the main draw is listed as open. Its date is scheduled.
  Bonus winners may already exist. The listing can lag and its revision
  time is unknown. Dates alone do not confirm a draw has taken place.
- Cite the draw URL, source and UTC retrieval time. `latest_data` is the
  newest readable draw date with a published number across all pages.
  `total` includes open and skipped rows, `returned` counts filtered results.
  Report any partial flag, warnings and skips. Never infer that a ticket
  lost from a missing result.
- Exit 2 means invalid input or no match in this window. Exit 4 means
  blocked or limited, 5 a network error and 6 unverifiable data or paging.

The [general terms](https://www.dreamhomeartunion.com.au/about/terms-and-conditions)
identify RSL Queensland as operator. The site carries a copyright notice
and no open reuse licence was identified. Check permission for republication
or commercial use. [robots.txt](https://www.dreamhomeartunion.com.au/robots.txt)
disallows automated access to this path for named crawlers including GPTBot
and signals no AI training. Check that your use is allowed.
See [source notes](references/source-notes.md).
