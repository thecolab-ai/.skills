---
name: au-early-settler
description: "Check an Early Settler Australia furniture link for listed and regular AUD prices, SKU, materials, technical details, product and carton dimensions, and published assembly details. No store availability, shipping, fit or assembly advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Early Settler Australia"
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
  thecolab.source_url: "https://earlysettler.com.au/"
  thecolab.allowed_domains: "earlysettler.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Early Settler Australia furniture

Use a furniture link from [Early Settler](https://earlysettler.com.au/)
without tracking or variant parameters, or the handle after /products/.
Copied handles may include curly quotes, macrons or typographic dashes.
Check the returned title and SKU against the intended item.
Only single-offer pages with a Specs & Dimensions table listing height,
width and depth are supported. One request, no search or pagination.

```bash
python3 skills/au-early-settler/scripts/cli.py https://earlysettler.com.au/products/alexis-2-5-seater-velvet-sofa-eucalyptus
python3 skills/au-early-settler/scripts/cli.py torino-3-seater-modular-chaise-chocolate-1 --json
python3 skills/au-early-settler/scripts/cli.py deva-bedside-with-marble-top-natural
```

Use the listed title and SKU. Old URLs can describe a different seat count.
Keep the source units and carton axis order. Distinguish product weight
from weight limit. Assembly details are source estimates. No store availability,
shipping, variant selection, fit or assembly advice.

JSON results give the Specs & Dimensions labels and values. Use
`meta.price_aud` for the displayed price and `meta.regular_price_aud` for
a labelled regular price when present. `meta.details` holds additional
Product Details and Technical Details rows such as materials, colour,
warranty wording and seating firmness. Keep the retailer’s wording.
If `meta.skipped_count` is positive, name the omitted rows or optional
tables in `meta.skipped_rows` when reporting partial specifications.
An unreadable optional table counts as one omission. Identical label and value
pairs appear once. Meta gives the source URL,
UTC retrieval time, heading, SKU, displayed AUD price, row count, carton
rows and any declared number of cartons or assembly details. Null means
unknown. Only numbered carton rows count towards `carton_rows`. Preserve
carton weight and additional measurements separately. Report partial carton
dimensions when `carton_dimensions_partial` is true (fewer numbered rows
than declared cartons). Without a declared total, this flag is null.
No update date.
The optional offer validity date is metadata, checked against the Sydney
calendar, and cannot confirm the end of a promotion.

Exit 2 invalid input or missing product, 4 blocked or limited access,
5 network error, 6 changed, inconsistent, expired or unsupported data.
[Early Settler terms](https://earlysettler.com.au/pages/terms-conditions)
allow price corrections. © Early Settler, all rights reserved. No open
licence identified. See [source notes](references/source-notes.md).

Early Settler’s robots.txt restricts collection filters and sorting, outside the product pages used here.
