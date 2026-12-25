---
name: nz-coffee-supreme
description: "Check Coffee Supreme New Zealand online coffee bean and ground coffee bag prices in NZD by blend, grind and pack size, with the variant availability flag. Excludes cafe stock, shipping, subscriptions and checkout discounts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "food-and-fuel"
  thecolab.source_owner: "Coffee Supreme"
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
  thecolab.source_url: "https://coffeesupreme.com/collections/coffee"
  thecolab.allowed_domains: "coffeesupreme.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Coffee Supreme NZ bag prices

Run from the skill folder. No authentication required.

```bash
python3 scripts/cli.py --coffee "Supreme Blend" --grind "Whole Beans"
python3 scripts/cli.py --coffee "Ethiopia Guji Filter" --weight 500g --grind "Plunger Grind" --json
python3 scripts/cli.py --coffee decaf --weight 1kg --grind "Whole Beans"
```

Search by part of a coffee title. Grind and weight must match the option
labels, including spaces. Matching ignores case. Omit filters to list
all Grind and Weight variants. Filters matching no listed bag exit 2. If the
shop displays "No products found" for the whole collection, the lookup succeeds
with no results and a note that stock is unknown. A collection with products but
no such bags, or with neither products nor that notice, exits 6. Add `--json` for
rows with product links, `total` matches and `listed` variants before filters.

Use only for one-time bag prices in NZD in the [coffee collection](https://coffeesupreme.com/collections/coffee).
Excludes gift labels, single serves, bundles and drinking chocolate.
`available` is the online variant flag at retrieval. It cannot confirm
stock at a cafe or delivery, shipping costs or subscription offers.
`published_at` is the product's original publication with its source
UTC offset. No price update date is given. Retrieval time is UTC.

Coffee Supreme's [terms of service](https://coffeesupreme.com/policies/terms-of-service)
say that placing an order entails agreement to the terms and conditions.
This lookup places no orders. No catalogue reuse licence was identified.
Credit and link to Coffee Supreme. MIT covers the code.
See [source notes](references/source-notes.md).
