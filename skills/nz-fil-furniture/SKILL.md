---
name: nz-fil-furniture
description: "Search FIL Furniture in New Zealand for office chairs, desks and other furniture, with NZD prices, condition, location and listed stock. No delivery estimates or reservations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "FIL Furniture"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://filfurniture.co.nz/wp-json/wc/store/v1/products"
  thecolab.allowed_domains: "filfurniture.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# FIL Furniture NZ

Search the [catalogue](https://filfurniture.co.nz/) from this directory.
Use a keyword or quoted phrase. The shop can match text beyond the title.

```bash
python3 scripts/cli.py chair
python3 scripts/cli.py desk --page 2 --json
```

- Report the full title, SKU, location, condition, stock wording and product
  link. Items with the same name can have different prices and locations.
  Null means unknown. A location list gives no per-branch stock split.
- Give the listing price in NZD including 15% GST, excluding delivery and
  installation. It can be a starting price for one configuration.
  Back-orders do not imply stock on hand.
- Each request reads one page of up to ten matches. Give the page, total,
  UTC retrieval time, catalogue modification time and any skipped rows.
  Item update dates are unknown. Follow `next_page` until null for more.
  `paging_complete` means this response covers the only page.
  A partial page has missing or unverified entries, even on the last page.
- A search with no matches exits 0 with no results. Stock stays unknown.
  Exit 2 means invalid input or a page past the last, 4 blocked or limited, 5 fetch
  failure and 6 unverifiable format or catalogue date.

FIL's [sale terms](https://filfurniture.co.nz/terms-and-conditions/) say
stock is not guaranteed, prices can change and second-hand items are sold
as is. No open data licence identified. MIT covers the code only.
See [source notes](references/source-notes.md).
