---
name: au-baby-gear-prices
description: "Search Baby Village and Baby Kingdom in Australia for prams and baby gear, then compare two listings by AUD variant price, colour, SKU and exact shared barcode. No stock, safety, suitability or checkout advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "retail"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.babyvillage.com.au/"
  thecolab.allowed_domains: "www.babyvillage.com.au,www.babykingdom.com.au"
  thecolab.last_verified: "2026-12-23"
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

- Quote each shop's product title, variant, link and AUD price including GST.
  Keep any bundle wording. Prices exclude delivery and checkout extras.
  This skill does not check promotions, delivery dates or stock.
- `shared_barcode` reports whether the same numeric barcode is present on the
  other listing. Null means missing or unsupported format. A match can occur
  on a bundle, and cannot establish identical contents. Never substitute an
  SKU, name or colour for a barcode match. No safety or suitability assessment.
- Each entry in `meta.sources` gives a URL, UTC retrieval time, returned count
  and, for comparisons, product update timestamp. Variant updates also retain
  their source offsets. Price change dates are unknown. Totals in comparisons
  cover the two selected products only.

## Terms

[Baby Village](https://www.babyvillage.com.au/pages/terms-conditions) and
[Baby Kingdom](https://www.babykingdom.com.au/pages/terms-and-policies)
state prices include GST and may be corrected. Neither terms page grants
an open data licence. Check reuse rights before sharing. Send only product
queries and never customer information. See [source notes](references/source-notes.md).
