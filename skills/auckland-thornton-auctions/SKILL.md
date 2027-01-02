---
name: auckland-thornton-auctions
description: "Check general goods auctions listed by Thornton Auctions in Auckland, New Zealand. Returns sale names, displayed start and end times, venues, viewing and collection notes and details links by sale ID. No lot deadlines, bids, prices or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Thornton Auctions Ltd"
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
  thecolab.source_url: "https://www.thorntons.net.nz/"
  thecolab.allowed_domains: "www.thorntons.net.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Thornton Auctions in Auckland

Read [Current Auctions](https://www.thorntons.net.nz/#auctions-start).
Start with the unfiltered board as sales roll off.

```sh
python3 skills/auckland-thornton-auctions/scripts/cli.py --json
python3 skills/auckland-thornton-auctions/scripts/cli.py
```

- Optionally pass `--id` with the exact numeric `sale_id` from the board
  or `--query` with a title or listed venue fragment. Both filters can be combined.
- Report any partial warning with the number and IDs of skipped cards.
  The board total includes these cards. A filter only checks verified data.
- Cite Thornton Auctions, the sale and board URLs, title, UTC retrieval
  time and the published labels. Use Pacific/Auckland time. The opening
  label omits its year. The calendar confirms the end date including year.
  End times can be staggered. Check individual lots separately. A listed
  end in the past does not establish that the sale has finished.
- Give the venue as printed or unknown when absent. Report `viewing` and
  `collection` as printed when available. They are excerpts from individual
  cards, may be stale and do not establish the venue or confirmed dates.
  A missing note means unknown. A listed venue may differ from
  the auction house address. No bids, live state or lot prices.
- The [robots file](https://www.thorntons.net.nz/robots.txt) requests a
  10-second crawl delay. Space requests accordingly.

© Thorntons Auctions. All rights reserved. No open licence found.
See the [conditions of sale](https://www.thorntons.net.nz/terms-and-conditions)
and [source notes](references/source-notes.md).
