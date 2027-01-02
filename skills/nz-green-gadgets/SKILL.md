---
name: nz-green-gadgets
description: "Look up Green Gadgets New Zealand refurbished phones and devices by model. Check NZD prices and online availability by storage, colour and seller condition, including separate new-battery listings. No battery health, trade-in quotes or delivery estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Green Gadgets NZ"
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
  thecolab.source_url: "https://shop.greengadgets.co.nz/"
  thecolab.allowed_domains: "shop.greengadgets.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Green Gadgets NZ

Check a refurbished device on the [New Zealand storefront](https://shop.greengadgets.co.nz/).
Run from this skill directory.

```bash
python3 scripts/cli.py suggest "iPhone 13"
python3 scripts/cli.py variants apple-iphone-13-new-battery --available
python3 scripts/cli.py variants samsung-galaxy-s22-5g --json
```

- Suggestions are up to ten related products. There is no total or
  next page. Match the exact model and handle. A new-battery listing
  can have a separate handle and price.
- Check `title_contains_query` for the search phrase. Suggestions may
  include other models. The product-level `available` flag and NZD price
  range do not establish which options are available at which price.
- By default all published options are returned for that handle.
  `--available` shows only options marked available online. Totals
  cover the full product before filtering. The cheapest option may
  be unavailable.
- Report `skipped_count` and `skipped` for partial listings.
  The availability count covers only verified variants.
- Quote the full listing title, exact options, seller grade, displayed
  NZD price, availability flag and variant link together. Condition and
  new-battery labels come from the seller. Battery health, stock count,
  delivery and checkout price are unknown.
- Include UTC retrieval time. The feed timestamp tracks retrieval, so `latest_data` is null.
  The age of individual prices and availability is unknown.
- Invalid input and unmatched availability filters exit 2. Blocks and rate limits exit 4,
  network failures 5 and inconsistent feeds 6.

The [terms](https://shop.greengadgets.co.nz/pages/terms-conditions)
identify Assurant Australia Pty Limited trading as Green Gadgets and
describe dispatch from Sydney. No open licence identified. MIT applies
to code only. See [source notes](references/source-notes.md).

A verified response listing no suggestions succeeds with empty results.
