---
name: nz-3d-printer-store
description: "Search 3D Printer Store in New Zealand for filament, resin, 3D printers, parts and supplies. Read NZD prices excluding GST, sale prices and online stock or backorder labels. No store counts, variant inventory or orders."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "3D Printer Store"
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
  thecolab.source_url: "https://3dprintingservices.co.nz/shop/"
  thecolab.allowed_domains: "3dprintingservices.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# 3D Printer Store NZ

Search the [online shop](https://3dprintingservices.co.nz/shop/) from this directory.

```sh
python3 scripts/cli.py petg
python3 scripts/cli.py "PETg CF – Carbon Fiber" --json
python3 scripts/cli.py printer
python3 scripts/cli.py printer --page 2 --json
```

- The store searches its catalogue, including parts and service listings.
  Use up to 100 characters. For several words, the store looks up one
  term and the skill checks every word as a substring of the name or SKU
  in any order. Quotes, macrons and dash styles are optional. Keep the
  plus in PLA+. Hyphenated numeric SKUs stay together even in a query
  such as "76664-1 PETG". At 100 candidates the skill falls back to
  literal phrase results and marks them partial. Counts and paging
  then cover that phrase only. Keep the name,
  SKU and product link. A match does not establish compatibility.
- Prices are NZD excluding GST. Report sale and regular amounts separately.
  For variable prices, quote both `price_min_nzd_ex_gst` and
  `price_max_nzd_ex_gst`. Single prices are null for ranges.
  The source gives no price date. Include the UTC retrieval time and cite
  the listing. Prices can change without notice.
- Give the online availability label and stock text together. Backorders
  take precedence over a positive in-stock flag. An item can be marked
  not purchasable. For variable products, `option_labels` lists published
  choices such as nozzle diameters. Stock applies to the parent only.
  No branch counts, delivery promises, quotes or orders.
- Pages 1–1000 hold up to ten products each by ascending ID. Follow
  `next_page` until null. The total is unknown until the last page, where
  it includes skipped listings after local filtering.
  Report skipped IDs or source positions and counts as partial.
  This includes an invalid ID on the next page’s preview record. A later page excludes earlier matches.
  The catalogue may change between calls.
- Invalid input or page past the end exits 2, blocked access 4, network failure 5,
  no verifiable listings or changed page format 6.

## Terms

[Product pages](https://3dprintingservices.co.nz/product/petg-3d-printing-filament-1-75mm-1kg-red-nz/)
state prices exclude GST and may change without notice. No public data
licence or commercial reuse grant found. Check permission for reuse.
MIT covers the code. See [source notes](references/source-notes.md).

A verified response listing no products succeeds with empty results. Pages past the end exit 2.
