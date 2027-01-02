---
name: adelaide-jeffries
description: "Read Jeffries online garden prices in Adelaide, South Australia. List products or check one compost, soil, potting mix, sand or mulch price with the unit wording and data sheet links. No delivery quotes, volume estimates or orders."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.place: "adelaide"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Jeffries Group"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://jeffries.com.au/home-gardening/shop/"
  thecolab.allowed_domains: "jeffries.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Adelaide Jeffries

Look up [Jeffries home gardening](https://jeffries.com.au/home-gardening/shop/)
prices in Adelaide, South Australia. List the shop or use `--search` for
words in a product name in any order. Then use an exact
slug to verify the price against the product page and see its unit.

```bash
python3 skills/adelaide-jeffries/scripts/cli.py
python3 skills/adelaide-jeffries/scripts/cli.py --search "Gardener’s Choice" --json
python3 skills/adelaide-jeffries/scripts/cli.py jeffries-forest-mulch --json
python3 skills/adelaide-jeffries/scripts/cli.py jeffries-special-soil
```

- Report the product link, AUD price, basis, quantity_per_unit and any
  partial warning. Stock is unknown. Listing prices have no unit label.
  A null quantity for a per-unit price means unknown. Never infer a
  volume from another product or the general trailer guide. Cite
  `unit_image_url` when a verified graphic supplies the quantity.
- Report totals, skipped listing positions and names in `skipped`, and retrieval time in UTC.
  The shop fits on one page. latest_data is the page revision with
  its original offset. The shop revision can be years older than prices.
  The source gives no price effective date.
- Data sheet links come from the product page. Contents are unchecked.
  Unknown slug in a populated shop exits 2, access block 4, network error 5 and conflicting
  prices, unverifiable matches or a changed page 6.
- [Online store terms](https://jeffries.com.au/about-us/terms-and-conditions/)
  include GST and place responsibility for use of website information on
  the user. Shipping is separate. Delivery charges differ across pages.
  No quotes, calculations, purchases or delivery checks.

© Jeffries. No open licence or commercial reuse grant identified.
See [source notes](references/source-notes.md).

A missing count, no readable products or conflicting counts cause a source error. The hidden filter message also appears on populated pages.
