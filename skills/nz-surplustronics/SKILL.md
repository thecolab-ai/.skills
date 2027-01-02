---
name: nz-surplustronics
description: "Search Sound Division NZ (Surplustronics) electronics and audio by name or product code. Look up GST-inclusive volume prices and Henderson and Albany store stock. No orders or reservations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Sound Division NZ"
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
  thecolab.source_url: "https://surplustronics.co.nz/"
  thecolab.allowed_domains: "surplustronics.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Sound Division NZ (Surplustronics)

Run from this directory. Search by product name or code, then copy a
returned handle to check volume pricing and stock at both Auckland stores.

```bash
python3 scripts/cli.py search xlr --page 14
python3 scripts/cli.py product 3074-stylus-philips-ag3016
python3 scripts/cli.py product 2793-led-50mm-ultra-bright-6000-mcd-green --json
```

- Search results can include related products. `sku_matches_query` compares
  the full code with the search ignoring case, accents, quotes, dashes
  and spaces. For example, `N017` matches `N 017`. Several printed codes
  can normalise alike. Check the printed code, name and size.
  Search cards show the current GST-inclusive NZD price and a regular
  price only when crossed out. Report any skipped prices as unknown.
  Give the page and returned versus total results. Follow
  `next_page` for up to 24 per page. Broad searches have stopped after
  1,000 products even when the site reports more. An empty later page within
  that total exits 2 with an incomplete access warning. Report the gap
  and use a narrower search. A null next page alone cannot prove coverage.
- Product detail gives the listed NZD price including GST at each
  “Buy N+” threshold. Preserve packs and units in the full name.
  Report the Henderson and Albany stock labels separately, including
  any call-to-confirm wording. No quantities or pickup guarantees.
- Include the source URL and UTC retrieval time. The site gives no stock
  update date. Report partial results and name any skipped cards, price
  rows or stores. A null label is unknown. Do not extrapolate tiers.
- Invalid input or a page past the end exits 2, access limits 4, fetch failures 5
  and unverifiable data 6.

© Sound Division. All rights reserved. The [terms of trade](https://surplustronics.co.nz/terms-of-trade)
refer to account holders. No open licence identified for the public
catalogue. MIT covers the code only. See [source notes](references/source-notes.md).

A confirmed empty first page exits 0 with `results: []`. Inconsistent results exit 6.
