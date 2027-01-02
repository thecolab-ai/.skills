---
name: nz-sew-it
description: "Check sewing machine and craft supply prices and online availability by thread colour or variant at Sew It in New Zealand. Search by model or name. Excludes store stock and shipping."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Sew It"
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
  thecolab.source_url: "https://www.sewit.co.nz/"
  thecolab.allowed_domains: "www.sewit.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Sew It New Zealand

Run from this directory. Use a suggestion handle to look up a product.
The optional filter matches part of an option name or SKU, ignoring case.

```bash
python3 scripts/cli.py suggest overlocker
python3 scripts/cli.py product coats-thread-5000m-tkt120 --find 22GAM
python3 scripts/cli.py product janome-8004d-overlocker --json
```

- Suggestions are partial, with at most ten products and no catalogue total.
  Use only the product page for prices. Some machines require an enquiry.
- Give the full product name, option, SKU when shown, online availability,
  price in NZD, price validity date, variant URL and retrieval time in UTC.
  The date is checked against the New Zealand calendar. It gives no stock
  update time or guarantee. GST treatment and shipping are unverified.
- Report the returned and total option counts and name any skipped rows
  when partial. Coverage is limited to the options in this product page.
  A **Default** option has no further selection label.
- `suggest` with no suggestions exits 0 with no results. It does not show
  that the shop has no such product.
- Exit 2 means invalid input, an unknown product or no matching option, 4 blocked, 5 fetch failure and
  6 no verifiable listing, including enquiry-only prices.

© Sew It. No open licence identified. The [terms and conditions](https://www.sewit.co.nz/pages/terms-and-conditions)
disclaim accuracy and completeness and reserve the right to cancel sales
for pricing mistakes. See also the [terms of service](https://www.sewit.co.nz/policies/terms-of-service).
MIT covers the code only. See [source notes](references/source-notes.md).
