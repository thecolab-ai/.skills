---
name: nz-brewshop
description: "Check BrewShop New Zealand specials, brewing equipment and kegging supplies by page, with brands, displayed NZD prices and availability labels. Prices vary by connection location. No stock quantities or checkout totals."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "BrewShop"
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
  thecolab.source_url: "https://www.brewshop.co.nz/"
  thecolab.allowed_domains: "www.brewshop.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# BrewShop New Zealand

Read one category page. Run from this directory. Choose `specials`,
`equipment` or `kegging`. Category matching ignores case, quotes and accents.
Allow at least 10 seconds between requests.

```bash
python3 scripts/cli.py specials
python3 scripts/cli.py equipment --page 2 --json
```

- **Prices vary by connection location.** Run from New Zealand for NZ
  pricing. Quote the displayed NZD amount or range and that limitation. The
  [terms](https://www.brewshop.co.nz/terms/) say prices include 15% GST,
  exclude delivery and can change without notice. Overseas connections
  displayed different amounts with the same tax labels. GST treatment
  cannot be confirmed from the card.
- Give product name, brand, link and exact order label. Use `displayed_nzd`
  for the current listing. If present, `non_sale_nzd` is the separate
  non-sale amount on this card. It does not establish a past sale price.
  Missing brands and non-sale amounts are null. “Choose Options” does
  not confirm any particular variant or its price. “Add to Cart” gives
  no quantity or guarantee. Only listing prices are available.
- Report page number, returned and expected cards, any skipped positions
  with their titles where available (`skipped_names`) and next page.
  Category total is unknown. Follow `next_page` until null to reach the end. Include the source URL and retrieval time in UTC.
  No item update date or sale end date is provided.
- Invalid input or an out-of-range page exits 2, denied access 4, upstream
  failure 5 and unverifiable listings 6.

© Brewshop.co.nz. No open licence identified. MIT covers the code only.
See [source notes](references/source-notes.md).

A verified empty listing exits 0. No products listed in this category. Stock unknown.
