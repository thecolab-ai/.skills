---
name: nz-merchant-1948
description: "Find Merchant 1948 New Zealand shoes and check the displayed NZD price, colour, fit and width labels and online availability by size. No store stock, fit advice or checkout prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Merchant 1948"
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
  thecolab.source_url: "https://www.merchant1948.co.nz/"
  thecolab.allowed_domains: "www.merchant1948.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Merchant 1948 NZ shoes

From this directory, look up a style on [Merchant 1948](https://www.merchant1948.co.nz/).

```sh
python3 scripts/cli.py search boots
python3 scripts/cli.py shoe annabel-wide-fit-ankle-boot-black-leather
python3 scripts/cli.py shoe swansea-sandal-rose-gold --json
```

- Search returns up to five suggestions, including possible accessories.
  No paging or catalogue total. Match the style and colour using the
  handle, then use `shoe` for one colour with an EU size selector.
- Quote the displayed product price in NZD with the promotion wording
  when present. Some offers are already applied. Others apply at checkout.
  Never calculate a further discount. The search feed can omit a discount,
  so this skill only reports prices from the product page.
- Each EU size has its own online availability flag. No store availability,
  counts, holds or dispatch guarantees. Fit and width are the retailer's
  labels. Missing labels and promotions are unknown.
- Include the source URL and UTC retrieval time. No price or availability
  update time is published. A search with no suggestions exits 0
  with no results. That does not show the shop lacks an item. Invalid input exits 2, access
  blocks 4, network failures 5, and unverifiable listings or products without
  a size selector 6.

© Merchant 1948. The [terms](https://www.merchant1948.co.nz/pages/terms-conditions)
cover promotions, loyalty and reviews. No open licence for product data or
commercial redistribution permission identified. MIT covers the code.
See [source notes](references/source-notes.md).
