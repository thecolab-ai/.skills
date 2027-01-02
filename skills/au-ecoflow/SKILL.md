---
name: au-ecoflow
description: "Find Australian EcoFlow portable power station and solar bundle prices in AUD, compare-at prices, SKUs and online availability flags by model or variant. Includes refurbished and member-labelled options. No checkout, fit or stock guarantees."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "EcoFlow Australia"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://au.ecoflow.com/collections/portable-power-stations/products.json"
  thecolab.allowed_domains: "au.ecoflow.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# EcoFlow Australia portable power prices

Read the [Australian portable power station collection](https://au.ecoflow.com/collections/portable-power-stations)
using Python 3.

```bash
python3 scripts/cli.py --search EFDELTA2Max-AU
python3 scripts/cli.py --search "river 2 pro" --json
python3 scripts/cli.py --sku EFDELTA2Max-AU --json
```

Omit filters for all published collection variants. Use `--search` for
part of a product name, option or SKU, or a full variant ID. Use `--sku`
alone to match the whole SKU. Both filters ignore case, accents and
quotes and treat dashes as spaces. SKUs may repeat across listings.
Keep the product, option, variant ID and URL together. A model search
can include bundles, member offers, accessories and refurbished units.
`product_type` is the store's broad category and can cover accessories.

- Prices are AUD. Compare-at is a reference amount and may be absent or
  equal to the price. A zero is unconfirmed. Quote online availability as
  a feed flag only. Eligibility, stock quantity, shipping and checkout
  pricing are unknown. No equipment suitability or installation advice.
- Give the source, UTC retrieval time and feed timestamp with its supplied
  offset. It can reflect page load time, so `latest_data` is null. No price validity period is published.
- Report totals, paging and any partial flag, unknown fields or skipped
  positions. Feed timestamps over a day old have unknown freshness. A miss does
  not rule out products elsewhere on the site.
- Exit 2 means invalid input or a filter miss in populated data, 4 blocked, 5 unavailable and 6
  unverifiable data. All commands support `--json`.

© EcoFlow AU. All rights reserved. [Terms of service](https://au.ecoflow.com/policies/terms-of-service)
and [terms of use](https://au.ecoflow.com/pages/terms-of-use-1) reserve
intellectual property rights. No open licence or commercial reuse grant
identified. See [source notes](references/source-notes.md).

A verified empty collection exits 0 with `results: []`. Unreadable data still exits 6.
