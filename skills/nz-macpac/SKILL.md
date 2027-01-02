---
name: nz-macpac
description: "Search Macpac New Zealand by keyword for outdoor gear, clothing and tents. Show NZD listing prices, member, sale and clearance labels and item numbers. No size, stock or checkout guarantees."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Macpac New Zealand"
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
  thecolab.source_url: "https://www.macpac.co.nz/search/go"
  thecolab.allowed_domains: "www.macpac.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Macpac NZ

Run from the skill folder. Quote multi-word search terms.

```bash
python3 scripts/cli.py tent
python3 scripts/cli.py "sleeping bag" --page 2 --json
python3 scripts/cli.py clearance --json
```

- Report the full item number, name, displayed NZD price or range, label and
  product link together. Preserve **Members** for club pricing. A null label
  means the current price has no qualifier. Keep any `standard_price` and
  `was_price` separate from `displayed_price`. No stock, size, specific colour
  price, delivery or checkout guarantee.
- Give the source URL and UTC retrieval time. No price update date is given.
  Macpac can redirect to a category. Check item names against the original
  keyword. The script accepts the verified category aliases in the source
  notes. When `corrected_query` is present, name the term Macpac actually
  showed alongside the original query. Missing or conflicting search
  breadcrumbs on keyword grids exit 6. Single-product redirects
  do not supply a search grid.
- Each call reads one page of up to 12 items. Follow `next_page` until null.
  `total` is the site's advertised product count. `paging_complete` means the
  last page was reached with no omissions on that page. Report any partial
  pages, including skipped items and unaccounted slots. Rankings may change.
- Invalid input, pages past the end and single-product redirects exit 2. Access
  blocks exit 4, network failures 5 and unverifiable grids 6.

[Macpac terms](https://www.macpac.co.nz/terms.html) state prices include
applicable GST. Store prices can vary. © Macpac New Zealand Limited.
No open data licence found. MIT covers the code.
See [source notes](references/source-notes.md).
