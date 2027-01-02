---
name: au-baby-gear-prices
description: "Search Baby Village and Baby Kingdom in Australia for prams and baby gear, then compare two listings by AUD variant price, colour, SKU and exact shared barcode. No stock, safety, suitability or checkout advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Baby Village and Baby Kingdom"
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
  thecolab.source_url: "https://www.babyvillage.com.au/"
  thecolab.allowed_domains: "www.babyvillage.com.au,www.babykingdom.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian baby gear prices

Look up two retailers' public product listings. Both sites can rate-limit
cloud servers. Use a home connection if permitted and stop on a rate limit.
Run from this skill folder.

```bash
python3 scripts/cli.py search "Bugaboo Cub"
python3 scripts/cli.py compare bugaboo-cub-pram bugaboo-cub-pram --json
```

Search returns up to five suggestions **per retailer** without a date,
catalogue total or next page. Check which shop supplied each handle.
For `compare`, pass the Baby Village handle first and Baby Kingdom second.
Handles can differ. The two records are read sequentially.
Search normalises accents, quotes and dashes. The optional `price_min` and
`price_max` are suggestion amounts with no explicit currency. Use `compare`
for AUD prices. `compare_at_price_aud` is the shop's reference price when
supplied with explicit AUD currency. It does not establish a previous selling price or a saving.

- Quote each shop's product title, variant, link and AUD price including GST.
  Keep any bundle wording. Prices exclude delivery and checkout extras.
  This skill does not check promotions, delivery dates or stock.
- `shared_barcode` reports whether the same numeric barcode is present on the
  other listing. Null means missing, unsupported or inconclusive
  because the other listing had skipped variants. A match can occur
  on a bundle, and cannot establish identical contents. Never substitute an
  SKU, name or colour for a barcode match. No safety or suitability assessment.
- Each entry in `meta.sources` gives a URL, UTC retrieval time and returned count.
  Variant `updated_at` is null because the feeds can echo request time. Price change dates are unknown. Totals in comparisons
  cover the two selected products only. If `meta.partial` is true, report
  `skipped_count` and the shops and names in `meta.skipped`.

## Terms

[Baby Village](https://www.babyvillage.com.au/pages/terms-conditions) and
[Baby Kingdom](https://www.babykingdom.com.au/pages/terms-and-policies)
state prices include GST and may be corrected. Neither terms page grants
an open data licence. Check reuse rights before sharing. Send only product
queries and never customer information. See [source notes](references/source-notes.md).

Both stores’ robots.txt files point to the [Baby Village](https://www.babyvillage.com.au/agents.md)
and [Baby Kingdom](https://www.babykingdom.com.au/agents.md) agent policies.
Requests identify as ProductLookupBot/1.0. Server requests and remote or hosted browsers
require Web Bot Auth. This CLI does not sign requests.

A verified response listing no suggestions succeeds with empty results.
