---
name: au-valore-cellars
description: "Check Valore Cellars online bottle shop pricing in Australia by drink, mixer or exact product code. Includes pack labels, GST-inclusive AUD prices and catalogue stock flags. No in-store availability, mixed-six offers, purchasing or delivery."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Ultimax Corporation Pty Ltd trading as Valore Cellars"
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
  thecolab.source_url: "https://valorecellars.com.au/wp-json/wc/store/v1/products"
  thecolab.allowed_domains: "valorecellars.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Valore Cellars online prices

Use the CLI from this directory. Search by drink or brand, then copy the entire product code including any leading zeroes for one pack.

```sh
python3 scripts/cli.py search coopers --json
python3 scripts/cli.py search tonic --page 2 --json
python3 scripts/cli.py code 84-04770
```

Add `--json` for structured output. Each call returns one page of up to ten products in ascending ID order. Report the returned count and total. Follow `next_page` until null for more results. A multi-page response is always partial, even on the last page. Listings can move between requests.

Search uses the store's spelling with straight apostrophes and hyphens. After a verified zero it can try a simplified spelling. The source URL shows the actual query. Totals cover that spelling only. Report `skipped_count` and the named `skipped` listings on incomplete pages.

Use the listing's `attributes` for pack size, country, brand and ABV when supplied. Preserve printed units and flag conflicts with the product name.

Quote the full pack name and price in GST-inclusive AUD. The regular and current prices are for that listing. Mixed-six promotions, freight and in-store deals are outside the lookup. The catalogue stock flag gives no quantity or branch availability. Price dates and update frequency are unknown. Retrieval time is UTC. A failed search leaves availability unknown.

The [terms and conditions](https://valorecellars.com.au/terms-and-conditions/) restrict alcohol orders and supply to people aged 18 or older and require identification. Prices, specials and availability can vary between stores and the website. Valore Cellars reserves all rights. No open licence or commercial reuse grant was found. This skill only reads public listings.

See [source notes](references/source-notes.md) for supported fields and failure codes.
