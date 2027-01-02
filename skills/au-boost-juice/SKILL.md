---
name: au-boost-juice
description: "Look up Boost Juice Australia menu prices in AUD and energy in kJ by drink, snack, size or section. Default menu only. No local stock, orders, customisations or allergy advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Boost Juice Bars"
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
  thecolab.source_url: "https://www.boostjuice.com.au/order"
  thecolab.allowed_domains: "www.boostjuice.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Boost Juice Australia menu

Read the [Australian menu](https://www.boostjuice.com.au/order) without
selecting a store. Run from this directory.

```bash
python3 scripts/cli.py --name "Mango Magic"
python3 scripts/cli.py --section "Secret Menu" --name Daiquiri --json
```

Supply a name fragment or an exact section label. Both ignore case.
Optionally narrow results with `--size Orig`, `--size Med` or `--size Sml`.
The full words `original`, `medium` and `small` work too. A single
offering can have a size prefix like `Med` in its variant name.
Keep separate listings across sections even when their prices agree.
The optional `description` is product-level text. It can list ingredients
and warnings. Use the variant fields for price and energy.
Keep symbols such as ^ and † and refer to Boost's product notes for
caffeine and supplement warnings.

Quote the section, item, variant, AUD price and energy in kJ for the
same variant. The product page's starting price and displayed energy
can describe different sizes. These are default menu values before
store selection. Store prices and availability may differ. No orders,
extras, allergy checks or suitability advice.

Include the link, UTC retrieval time, unknown menu date, counts, partial
flag and named omissions. Totals count category listings before filters.
Unknown values are null. No paging. Exit 2 means invalid input or no match in a populated section,
4 blocked, 5 network failure, 6 changed data or no verifiable match in
partial data. See [source notes](references/source-notes.md).

[Boost Juice Bars terms](https://www.boostjuice.com.au/legal/terms)
restrict display and printing to personal, non-commercial use within
your organisation. No reproduction or distribution to third parties
without express prior written consent. Content may be inaccurate or
outdated. No open licence.
