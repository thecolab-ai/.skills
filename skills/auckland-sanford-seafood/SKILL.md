---
name: auckland-sanford-seafood
description: "Read online seafood prices, minimum weights, packs and Out of Stock labels from Sanford and Sons at Auckland Fish Market in New Zealand. No in-store inventory, delivery estimate or order."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Sanford and Sons"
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
  thecolab.source_url: "https://sanfordandsons.co.nz/buy-fish-and-seafood"
  thecolab.allowed_domains: "sanfordandsons.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland Sanford Seafood

Read [Sanford and Sons online listings](https://sanfordandsons.co.nz/buy-fish-and-seafood) from the Auckland Fish Market retailer. Run from this directory.

```bash
python3 scripts/cli.py snapper --json
python3 scripts/cli.py "Hoki Fillets"
python3 scripts/cli.py "Black Tiger" --json
```

- Supply part of a name, ignoring case and macrons, or omit it for the entire Shop Now grid. Quote the product link, price in NZD and exact pack together. Keep minimum weights and fractions. If pack and title disagree, give both and report the uncertainty.
- `stock_label` is the published Out of Stock label or null for unknown. A missing label gives no evidence that an item is available. These are online display prices including GST. Packaging and delivery are additional. No in-store quotes, quantities on hand, subscription calculations or ordering.
- The grid is undated. Include the UTC retrieval time, source URL and warnings. JSON gives `latest_data: null`, matched and listed counts and page completeness. Empty queries and no match exit 2, access refusals 4, network failures 5 and incomplete or changed grids 6.

© Sanford Ltd. All rights reserved. [Terms and conditions](https://sanfordandsons.co.nz/terms-and-conditions) section 14.4 permits downloads for personal use. Other alteration, reproduction, transmission or distribution requires prior written consent. See [source notes](references/source-notes.md).
