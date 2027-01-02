---
name: nz-farmshop
description: "Look up FarmShop New Zealand catalogue prices, variant sizes, pack quantities, SKUs and online availability for JOLT fencing, farm machinery, implements and parts. Browse by collection and filter by product words. Excludes freight, quotes, physical stock and orders."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "FarmShop"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.farmshop.co.nz"
  thecolab.allowed_domains: "www.farmshop.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ FarmShop

Run `scripts/cli.py` from this skill directory. Start with `collections` to find the exact handle for a category. Then use `products` for one collection. Both support `--json`.

```bash
python3 scripts/cli.py collections --query fencing
python3 scripts/cli.py products fencing-wire --query clamp
python3 scripts/cli.py products jolt --query "gate handle" --json
python3 scripts/cli.py products used-tractors --json
```

Search requires all space-separated terms as case-insensitive substrings. Collections match title or handle. Products match title, variant and SKU within the selected collection. A match can appear in several collections. Keep the product link, pack size and SKU together, including unavailable variants. A blank SKU is unknown.

- Prices are NZD strings per listed variant. [FarmShop's terms](https://www.farmshop.co.nz/pages/terms-conditions) say GST and other applicable taxes are added unless expressly included. The feed has no separate tax or freight amount. Zero feed prices become null, meaning price unknown.
- The online availability flag alone cannot confirm physical stock, delivery, a quote or a sale. Some collections include sold machinery. Keep the collection name and direct product link in the answer.
- Report `updated_at` and `retrieved_at` in UTC. The feed can refresh all timestamps together. Neither timestamp establishes when the price changed. `latest_data` is the newest returned feed timestamp.
- `total` counts matching collections or variants and `before_filter` counts records scanned. `collection_products` counts products before expanding variants. `complete` refers only to the selected scope.

[Source notes](references/source-notes.md) describe count checks and feed limitations. Run `scripts/test_contract.py` for offline checks and `scripts/smoke_test.py` for a live sample.
