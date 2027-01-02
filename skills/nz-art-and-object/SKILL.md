---
name: nz-art-and-object
description: "Search Art+Object’s New Zealand auction archive by year or title. Read a sale page for lot numbers, artists, titles and separately labelled NZ dollar estimates or prices realised. No bidding or valuation."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Art+Object"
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
  thecolab.source_url: "https://artandobject.co.nz/auction-archive"
  thecolab.allowed_domains: "artandobject.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Art+Object auction archive

Run in this directory with Python 3.10+ and network access.

```bash
python3 scripts/cli.py --year 2026 --query collectors --json
python3 scripts/cli.py --sale 220 --json
python3 scripts/cli.py --sale 220 --page 2 --json
```

- Browse the [auction archive](https://artandobject.co.nz/auction-archive).
  Omit filters for the full list. The query matches a case-insensitive
  substring of the auction title. Copy the exact sale number including
  any decimal part.
- Use `--sale` separately to follow the auction's **View prices realised**
  link. Read one page per call. Follow `next_page` until null for complete
  coverage. Search the returned lots locally by number, artist or title.
  The artist field can also contain a book author, subject or maker.
- Quote the sale number, NZ calendar date, lot number, label, NZD amount,
  source link and UTC retrieval time. The site's tooltip says **Price
  Realised** includes buyer's premium and GST. **Estimated Price** gives
  no sale outcome. Keep **Currently under offer** separate from sales.
  Null amounts are unknown or undisclosed. Never infer a hammer price or add fees.
- Report `page`, `pages`, `returned`, `total`, missing prices and any
  skips. A multipage result always has `paging_complete` false because
  only one page was read. `latest_data` is the latest verified sale date
  across the archive or the selected sale's date. Update time is unknown.

Art+Object's [buying guide](https://artandobject.co.nz/how-to-buy-at-auction)
and [conditions of sale](https://artandobject.co.nz/pdf/2020_Conditions_of_Sale.pdf)
describe estimates and bids in NZD and charges on successful bids.
No open reuse licence found. [robots.txt](https://artandobject.co.nz/robots.txt)
signals reference use, excludes AI training and disallows several named bots.
See [source notes](references/source-notes.md).

Missing auction cards or an unverifiable lot list exit 6.
