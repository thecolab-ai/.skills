---
name: nz-life-pharmacy-prices
description: "Check a Life Pharmacy New Zealand product URL or handle for the displayed NZD online price, crossed-out price and initial SKU. Flags differences with the structured offer. No store availability, checkout quotes, medicine information or advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Life Pharmacy NZ"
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
  thecolab.source_url: "https://www.lifepharmacy.co.nz/"
  thecolab.allowed_domains: "www.lifepharmacy.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Life Pharmacy NZ product prices

Read one initial product page on [Life Pharmacy NZ](https://www.lifepharmacy.co.nz/).
Use the canonical product URL or just the handle after `/products/`.
The only permitted query string is `?country=NZ`. Variant links are
unsupported. A product URL is required if the handle is unknown.

```bash
python3 scripts/cli.py la-roche-posay-anthelios-uvmune400-spf50-50ml
python3 scripts/cli.py https://www.lifepharmacy.co.nz/products/clinique-almost-lipstick-black-honey-1-9g --json
```

- Quote the title, initial SKU, `displayed_nzd`, any `crossed_out_nzd`,
  page URL and UTC retrieval time. The page has no price effective date.
- When `prices_differ` is true, show the separate `structured_nzd` amount
  with its label. Structured offers may omit a visible sale. A null
  comparison means the structured offer could not be verified. Report
  `meta.skipped` for partial results.
- Store prices can vary. This does not confirm availability, discounts
  applied later, delivery, checkout amounts or other SKU selections.
  Use only for retail price lookups.

[Site terms](https://www.lifepharmacy.co.nz/pages/terms-and-conditions)
permit personal, non-commercial copying or printing of portions. Other
uses of site materials require prior written consent from Pharmacy 277
Limited. Accuracy and currency are not guaranteed. No open licence found.
See [source notes](references/source-notes.md).

Life Pharmacy’s robots.txt excludes sorted and combined collection filters, which this lookup avoids.
