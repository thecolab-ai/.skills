---
name: au-source-bulk-foods
description: "Check Australian online prices at The Source Bulk Foods for rice, grains, beans, nuts, seeds, flour and baking, pasta and dried fruit. Includes advertised per-100g rates, weight options and fixed packs. No local stock, shipping or orders."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "The Source Bulk Foods"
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
  thecolab.source_url: "https://shop.thesourcebulkfoods.com.au/shop/"
  thecolab.allowed_domains: "shop.thesourcebulkfoods.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---


# The Source Bulk Foods Australia

Look up [online pantry listings](https://shop.thesourcebulkfoods.com.au/shop/) from this directory. Choose `rice`, `grains`, `beans-pulses`, `nuts`, `seeds`, `flour`, `pasta` or `dried-fruit`. Printed names such as `"Beans & Pulses"` and `"Flour & Baking"` also work. Optionally give words that must all occur in the product title, ignoring case.

```sh
python3 scripts/cli.py rice arborio --json
python3 scripts/cli.py beans-pulses lentil
python3 scripts/cli.py nuts "blanched almond" --json
```

- Quote `price_aud` with `per`. For bulk items, the rate per 100g can differ from the smallest selectable quantity. Give the relevant printed weight and its price from `weight_options`. Keep the retailer’s rounding. For fixed packs, give the full title and price per item.
- These are online AUD prices including GST. No store selected. Stock, in-store pricing, delivery and final totals are unknown. No effective dates are shown. Include the product URL and UTC retrieval time.
- Counts cover product cards in one category. Report partial results with the count and names in `meta.skipped_count` and `meta.skipped`. Unreadable cards can hide matches. A search with no verified matches and any skipped cards exits 6. Invalid input or a miss in a fully readable category exits 2, blocked access 4, network issues 5 and empty, changed or paged listings 6.

© The Source Bulk Foods. All rights reserved. [Shop terms](https://shop.thesourcebulkfoods.com.au/terms-conditions/) say prices change regularly and can differ in store. No open licence or commercial reuse grant identified. Attribute prices to the retailer. See [source notes](references/source-notes.md).

The shop’s robots.txt disallows search paths. The CLI reads category pages and filters locally.
