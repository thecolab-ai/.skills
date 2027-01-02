---
name: brisbane-sunnybank-fruit
description: "Check grocery, fruit and vegetable prices and online specials at Sunnybank Fruit Market in Brisbane, Australia. Returns product labels, AUD prices and storefront stock flags. No in-store guarantees, delivery checks or purchasing."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Sunnybank Fruit"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://sunnybankfruit.com.au/wp-json/wc/store/v1/products"
  thecolab.allowed_domains: "sunnybankfruit.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Sunnybank Fruit Market, Brisbane

Run from the skill folder. Search sends the product query to the public
store. Specials selects listings the store marks on sale. Both commands
read one page of up to ten products in ID order.

```bash
python3 scripts/cli.py search banana --json
python3 scripts/cli.py specials
python3 scripts/cli.py search each --page 2 --json
```

- Quote the title, pack or unit exactly as shown in the name, price in
  AUD, link and UTC retrieval time. A URL may suggest an obsolete unit.
  If the title has no unit, leave it unknown. The regular price is the
  store's comparison figure. Promotion dates and price freshness are unknown.
- Distinguish the store’s `is_purchasable` flag from `listed_in_stock`.
  Neither establishes in-store stock or delivery. The optional
  `short_description` can include the store’s stated origin.
- Search can include related products. Accents, quotes and dash styles are
  normalised. A verified zero count may trigger one more search with a
  spaced hyphen, as in “carrots - each”. For queries with an alternative
  spelling, later pages first check page one to choose the same spelling.
  Cite the query in the returned URL.
  Zero listings do not establish stock status.
- Report page, pages, total and returned. When partial is true, the result
  covers only part of the list. Use next_page with the same query to
  continue. Paging_complete means the last page was reached. Stock and
  prices can change between requests.
- If `meta.skipped_count` is present, report the partial result and the
  skipped entries in `meta.skipped`. Source totals include skipped records.

Copyright © Sunnybank Fruit. See the [store](https://sunnybankfruit.com.au/)
and [privacy policy](https://sunnybankfruit.com.au/privacy-policy/).
No explicit licence or permission for commercial reuse found. Check
permission before redistribution. See [source notes](references/source-notes.md).
