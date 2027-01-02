---
name: au-merlo-coffee
description: "Look up Merlo Coffee Australia online AUD prices and availability by bean name, pack size and grind in the Coffee Beans collection. Excludes café cups, store stock, subscription discounts and ordering."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Merlo Coffee"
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
  thecolab.source_url: "https://www.merlo.com.au/collections/coffee-beans"
  thecolab.allowed_domains: "www.merlo.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Merlo Coffee beans

Run from this directory with Python 3.10+ and network access. Read
[Coffee Beans](https://www.merlo.com.au/collections/coffee-beans).
The optional name and grind match substrings. Pack requires the full
label, including bag or tin. All filters ignore case. Without filters
the result includes every listed variant in this collection.

    python3 scripts/cli.py Espresso --grind "Whole Beans"
    python3 scripts/cli.py Private --pack "200g Tin" --grind Plunger --json
    python3 scripts/cli.py --pack "1kg Bag" --grind "Whole Beans" --json

- Give the variant link, coffee, pack, exact grind, AUD price and
  online availability together. Preserve grind numbers. Never assume
  that every pack comes in every grind.
- This collection excludes some other ranges. Missing combinations
  do not mean sold out. Online flags cannot establish shop stock,
  bag quantities, delivery, subscriptions or café drink prices.
- Cite source URL, returned and total variant counts, and UTC retrieval time.
  Feed timestamps (`updated_at`) can refresh on access. Product and price
  dates are unknown and `latest_data` is null. Report skipped variants and incomplete products if partial.

[Merlo's terms](https://www.merlo.com.au/policies/terms-of-service)
reserve rights to Merlo Coffee Pty Ltd and/or its suppliers. Use only
intentionally available information and avoid overloading the site.
Merlo may correct advertised prices. No open reuse licence identified.
MIT covers the code. See [source notes](references/source-notes.md).
