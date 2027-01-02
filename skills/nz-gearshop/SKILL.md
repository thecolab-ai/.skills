---
name: nz-gearshop
description: "Look up outdoor gear at Gearshop New Zealand. Find product suggestions and NZD price ranges, then check availability, SKU and price for each size or colour. No store counts, reservations or full catalogue search."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Gearshop NZ"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.gearshop.co.nz/"
  thecolab.allowed_domains: "www.gearshop.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gearshop NZ

Run from the skill folder. No account or key needed.

```sh
python3 scripts/cli.py suggest "sleeping bag"
python3 scripts/cli.py variants big-agnes-greystone-20-7degc-600-downtek-sleeping-bag --json
```

- `suggest` returns up to ten [Gearshop](https://www.gearshop.co.nz/)
  search suggestions. There is no total or continuation. Results are
  partial even when fewer than ten are returned. Absence does not rule
  out a product. The price range can include sold-out sizes.
- Use the exact handle with `variants` before quoting a size or colour.
  Keep the published size system, SKU if given and variant link. Counts
  refer to listed variants. The availability flag only describes online
  ordering. No shop inventory, backorder or fulfilment guarantee.
- Prices are NZD decimal strings. The compare-at field may be absent or
  equal to the price. It does not establish a discount or price history.
  Shipping and checkout totals are outside scope.
- Cite source URL and UTC retrieval time. The publication timestamp with
  offset applies to the product listing. Stock and price update times
  are unknown. See [source notes](references/source-notes.md).
- A search with no suggestions succeeds with no results. Bad input or an
  unknown handle exits 2, access blocks
  4, network failures 5 and changed data 6.

## Terms

[Gearshop's terms](https://www.gearshop.co.nz/policies/terms-of-service)
cover purchases and caution that stock levels may be inaccurate and
backorders discretionary. No open licence for catalogue reuse was found.
MIT covers the code.
