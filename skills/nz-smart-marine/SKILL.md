---
name: nz-smart-marine
description: "Check Smart Marine New Zealand branch stock for every size or variation on a product page. Returns the store's In Stock, Low Stock and Out of Stock labels from a product URL. No quantities, packages, prices or reservations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Smart Marine"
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
  thecolab.source_url: "https://www.smartmarine.co.nz/"
  thecolab.allowed_domains: "www.smartmarine.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Smart Marine NZ store availability

Use the full canonical [Smart Marine](https://www.smartmarine.co.nz/)
product link without tracking parameters. Run from this skill directory.

```bash
python3 scripts/cli.py https://www.smartmarine.co.nz/product/2161/mariner-classic-lifejacket --store Tauranga
python3 scripts/cli.py https://www.smartmarine.co.nz/product/14885/premium-pet-lifejacket-orange --json
```

- Omit `--store` for all listed branches. Otherwise use the exact branch
  name ignoring case. This reads one product, with no search or paging.
- Give the title, product SKU, variation, branch and stock label together.
  A size in stock at one branch can be unavailable at another. The SKU
  identifies the page and may cover several variations. No exact quantities,
  holds, suitability judgments or delivery availability.
- `total` counts verified variation and branch pairs before filtering.
  When `partial` is true, report the skipped count and names. Treat
  unlisted branches or omitted variations as unknown.
- Include the product URL and UTC retrieval time. The page has no stated
  inventory update time. Availability can change.
- Invalid input, unmatched stores and packages without a public panel
  exit 2. Refusals exit 4, network failures 5 and unreadable pages 6. An
  unmatched store also exits 6 when some store labels could not be read.

© Smart Marine Boating Fishing Outdoors Limited. All rights reserved.
The [conditions of use](https://www.smartmarine.co.nz/pages/conditions-of-use)
cover online sales and note that prices can differ between stores and the
website. No open licence identified. MIT applies to the code only.
See [source notes](references/source-notes.md).

Robots.txt excludes search, /products/details/ and review submission paths. Only canonical /product/ pages are read.
