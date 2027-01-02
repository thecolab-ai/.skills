---
name: au-altronics
description: "Check Altronics Australia electronics stock by store and delivery, plus GST-inclusive AUD prices and published quantity tiers from a product link. No exact quantities or reservations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Altronics"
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
  thecolab.source_url: "https://www.altronics.com.au/"
  thecolab.allowed_domains: "www.altronics.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Altronics Australia prices and stock

Use a product URL from [Altronics](https://www.altronics.com.au/) without
query parameters or the slug after /product/. Mixed case and a trailing slash
are accepted. A SKU alone is insufficient.
One request for one product. No search or pagination.

```bash
python3 skills/au-altronics/scripts/cli.py https://www.altronics.com.au/product/z6302g-raspberry-pi-4-model-b-board-4gb --json
python3 skills/au-altronics/scripts/cli.py z6302k-raspberry-pi-5-single-board-computer-8gb-ram
python3 skills/au-altronics/scripts/cli.py q1135-micron-true-rms-autoranging-digital-multimeter
```

Return the displayed SKU, AUD price per item including GST, additional
quantity breaks if shown and stock labels for the eleven stores and Delivery.
Use the page legend. Low - Call is a separate label. Keep delivery separate
from store availability. No exact quantities, reservations, delivery date,
reseller pricing or stock guarantee.

JSON results contain location and stock_label. Meta gives the source URL,
UTC retrieval time, location count, each_aud and bulk_prices. Include
brand and GTIN from product metadata when present. Keep leading zeros. For sale
prices, was_aud records the crossed-out amount for that quantity only.
Use each_aud for the current price. If partial is true, report skipped_count
and skipped locations or price rows. Never infer stock for missing stores.
Only treat an empty tier list as each-only pricing when pricing is complete. No stock or price timestamp.
Exit 2 invalid link or 404, 4 blocked or limited, 5 network failure,
6 changed, incomplete or inconsistent product page. This site can refuse
cloud servers. Use a home connection.

[Altronics conditions of use](https://www.altronics.com.au/conditions-of-use)
say prices are for direct purchases, reseller prices may differ, and content
can change without notice. © Altronics, all rights reserved. No open licence
identified. See [source notes](references/source-notes.md).
