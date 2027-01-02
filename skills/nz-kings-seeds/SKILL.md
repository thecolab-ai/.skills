---
name: nz-kings-seeds
description: "Look up Kings Seeds New Zealand retail seed packet prices, SKUs, packet quantities and online availability by collection, variety or SKU. Only .pkt listings, excluding bulk and wholesale prices, stock counts, delivery and orders."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Kings Seeds (NZ) Ltd"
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
  thecolab.source_url: "https://www.kingsseeds.co.nz"
  thecolab.allowed_domains: "www.kingsseeds.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Kings Seeds retail packet prices

Use the [Kings Seeds NZ storefront](https://www.kingsseeds.co.nz) to look up retail packets in one seed collection.

```bash
python3 scripts/cli.py collections --query tomato
python3 scripts/cli.py products carrot --query 'black nebula'
python3 scripts/cli.py products tomatoes --query "black" --json
python3 scripts/cli.py products spring-onion --json
python3 scripts/cli.py products new-zealand-natives --query 'kōwhai'
```

- `collections` lists public collection titles containing the word Seed or Seeds and their handles. With `--query`, it searches all public collections, including New Zealand Natives. Some have no seed packets. Use one exact handle with `products`. Search matches all words as case-insensitive substrings of title and handle or product title, size, SKU and store badges. Badges are the retailer’s labels. Matching ignores accents, quotes and dash styles.
- Only variants with a `.pkt` SKU qualify. Include the packet quantity as written, the SKU and product link. Null quantity or price means unknown. Keep unavailable packets labelled. An online flag cannot establish stock counts, delivery or order acceptance.
- `collection_products` counts all products before the packet filter. `products_without_pkt` counts confirmed exclusions. Report `skipped_count` and `skipped` for unverifiable collections or products separately. `before_filter` and `total` count records before and after the word search. Paging covers only the selected scope.
- Under the [terms](https://www.kingsseeds.co.nz/pages/terms-conditions), retail prices are normally NZD including GST, subject to change. Freight is separate. Wholesale tax treatment differs. This reader excludes bulk options and gives no wholesale quotes or growing advice. © Kings Seeds (NZ) Ltd. All rights reserved. Check permission for reuse.
- Include source URL, collection update when available and retrieval time in UTC. Feed timestamps may refresh on access. The actual price change date is unknown.

See [source notes](references/source-notes.md) for collection limits.

Kings Seeds robots.txt restricts sorted and plus-filtered collection URLs, so use plain collection paths and feed paging only.

A verified empty listing exits 0. Check the source before relying on availability.
