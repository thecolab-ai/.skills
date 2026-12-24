---
name: au-inova-filters
description: "Look up replacement air purifier filters and bundles by INOVA series in Australia. Returns SKUs, AUD prices, product links and online availability from the listed collection. No fit guarantees, health advice or orders."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "retail"
  thecolab.source_owner: "INOVA Air Purifiers Australia"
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
  thecolab.source_url: "https://inovaairpurifiers.com.au/collections/replacement-filters"
  thecolab.allowed_domains: "inovaairpurifiers.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# INOVA air purifier filters in Australia

Read an INOVA [replacement filter collection](https://inovaairpurifiers.com.au/collections/replacement-filters).
Choose elevate, e7, e8, e20, de20, airlite, mini or virus.

```bash
python3 skills/au-inova-filters/scripts/cli.py e8
python3 skills/au-inova-filters/scripts/cli.py virus --json
```

- Report the collection, product title, link, SKU, AUD price and online
  availability. Keep pack sizes. A listing does not establish fit.
  The Virus Series includes multiple models. The Elevate page also
  mentions Core Series. Confirm model compatibility with the supplier.
- Product update and price effective dates are unknown. Both updated_at
  and latest_data are null because feed timestamps track retrieval.
  Include the UTC retrieval time, source URL and returned versus total.
  If partial, quote the skipped positions and unknown field positions.
  Null means unknown.
- A collection showing "No products found" with an empty feed exits 0 with
  no results. That says nothing about supply elsewhere.
- Unknown series exits 2, access block 4, network error 5 and a changed,
  paginated or unverifiable collection 6. No physical stock, shipping
  quotes, orders or filtration performance guidance.

[Terms of service](https://inovaairpurifiers.com.au/policies/terms-of-service)
state AUD prices include GST unless otherwise stated in writing.
© Inova. All rights reserved. No open licence or commercial reuse grant
identified. See [source notes](references/source-notes.md).
