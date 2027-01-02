---
name: nz-meat-direct
description: "Look up Meat Direct NZ online butcher prices including GST for a specific cut or pack, with listed weights, options and shop notices. Search product URL names first. No live stock, ordering, delivery charges or final weighed totals."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Meat Direct Limited"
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
  thecolab.source_url: "https://meatdirect.co.nz/product-sitemap.xml"
  thecolab.allowed_domains: "meatdirect.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Meat Direct NZ listed prices

Run from the skill folder. Search for words in [product URLs](https://meatdirect.co.nz/product-sitemap.xml),
then pass the exact slug to price. URL names can be outdated. Use the actual
title and options from the product page when quoting prices. Decimal weights
such as `1.6kg` match URL text like `1-6kg`. Case, macrons, apostrophes
and dash styles are optional.

~~~sh
python3 scripts/cli.py find "beef mince"
python3 scripts/cli.py price beef-mince-premium --json
python3 scripts/cli.py price ham-champagne
~~~

- For price lookups always include the shop notice. It can announce closures even when prices
  are visible. A null out-of-stock notice leaves stock unknown. Never infer
  order acceptance, pickup times or delivery availability.
- Show each listed price in NZD including GST, excluding delivery, alongside
  its exact option labels. Empty options mean one advertised amount. Leave
  unspecified pack sizes and weight units unknown. The [terms](https://meatdirect.co.nz/terms-and-conditions/)
  say some ham and salmon orders need weighing before the final price is confirmed.
- Check `meta.pack_notes` for selected product description excerpts about
  weight, price basis, additional payments, pet use and pack contents.
  These may be incomplete.
  `meta.original_price_nzd` is the crossed-out amount for a marked sale.
- Give the source link, UTC retrieval and page modification time. The
  effective price date is unknown. The index and option lists have no paging.
  Counts cover matching URLs for find and listed price options for price.
- © Meat Direct Limited. No open licence found. Check permission for
  commercial reuse or redistribution. See [source notes](references/source-notes.md).

Report any `meta.skipped_count` and `meta.skipped` entries. Prices or links
may be incomplete. A miss with skipped links or an empty index exits 6.
A missing slug in a verified index exits 2.
