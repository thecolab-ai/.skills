---
name: nz-hyper-drive
description: "Look up tyre prices at Hyper Drive New Zealand by size such as 205/55R16. Show brand, model, load and speed label and Now or From NZD price. No vehicle fitment, installed quote or stock guarantee."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Hyper Drive NZ"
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
  thecolab.source_url: "https://www.hyperdrive.co.nz/products/category/227/tyres"
  thecolab.allowed_domains: "www.hyperdrive.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hyper Drive NZ tyre listings

Use a size from [Hyper Drive](https://www.hyperdrive.co.nz/products/landing/227/tyres)
in width/profileRrim form, such as 205/55R16. Run from this directory.
Spaces around the slash and R are allowed. The optional brand filter
matches part of a name, ignoring case, accents, quotes and dash styles.

```bash
python3 scripts/cli.py 205/55R16 --brand zeta
python3 scripts/cli.py 265/65R17 --json
```

- Report brand, full model including any set size, size and rating label,
  price qualifier, price, URL and retrieval time in UTC. No revision date
  is supplied. Quote `size_and_rating` as printed. If
  `rating_unknown` is true, the full rating is unverified. Report any
  recognised `load_index` or `speed_symbol` and leave missing parts unknown.
  Preserve **From** for a starting price and **Now** for the
  displayed amount. The linked product may offer other variants and prices.
- Treat prices as listings only. A card may cover several options or a
  set. No vehicle compatibility, stock or installed price is established.
  Fitting, Tyrewise and delivery charges may apply at checkout.
- Coverage is partial. Give the returned count, main grid count and any
  skipped cards, including hidden offers and unverifiable prices.
  The page gives no verified catalogue total or end marker.
  Repeated promotional picks outside the main grid are excluded.
- Exit 2 means invalid input or no matching brand in a populated grid, 4 access refused,
  5 fetch failure and 6 unverifiable listing.

The [conditions of use](https://www.hyperdrive.co.nz/pages/conditions-of-use)
state prices are in NZD including GST where applicable. See also
[promotion and fitting terms](https://www.hyperdrive.co.nz/pages/terms-and-conditions-new).
© Hyper 2 Ltd. All rights reserved. MIT covers the code only.
See [source notes](references/source-notes.md).
