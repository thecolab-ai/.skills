---
name: canterbury-city-firewood
description: "Look up City Firewood delivery prices in Christchurch and Canterbury, New Zealand by wood or town. Lists ready-to-burn and burn-later prices per cubic metre and load, plus separate delivery charges. No stock, pickup prices or quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "City Firewood"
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
  thecolab.source_url: "https://www.cityfirewood.co.nz/pages/price-list"
  thecolab.allowed_domains: "www.cityfirewood.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# City Firewood delivery price list

From this directory, read the [delivery price list](https://www.cityfirewood.co.nz/pages/price-list).
Use `wood` or `delivery` for one section. Search matches a case-insensitive
substring of the wood name or the published delivery area. It also recognises
joined names like `offcuts` and the drying groups `ready to burn` and `burn later`.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py wood --search "blue gum"
python3 scripts/cli.py delivery --search Lyttelton --json
```

- Keep the drying group, product description and any delivery months
  alongside the NZD amounts. Distinguish the per-m³ rate and listed
  loads. Quote the seller's claims as such.
- Delivery is charged per load separately. Wood results include the verified
  local area and charge in `meta.local_delivery` when available. Preserve areas, ranges and
  distance-based wording. A missing town leaves the charge unknown.
  Exact address charges appear at checkout. No stock, pickup prices,
  recommendations, order totals or transactions.
- Include the source, last page modification with its UTC offset, UTC
  retrieval time, returned and readable totals and any skipped rows.

© City Firewood. The [terms](https://www.cityfirewood.co.nz/pages/terms-conditions)
cover orders, payment and delivery. Prices apply when the order is placed
unless otherwise agreed. No open licence or commercial reuse grant found.
See [source notes](references/source-notes.md).

The robots.txt restrictions on sorted and filtered collection pages do not cover the price list.
