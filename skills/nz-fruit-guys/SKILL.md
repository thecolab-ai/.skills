---
name: nz-fruit-guys
description: "Check Fruit Guys New Zealand home and office fruit box prices, GST labels, sizes, seasonal mix, delivery frequencies and holiday notices. Includes driver and courier terms. No postcode checks, availability or orders."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Fruit Guys NZ Ltd"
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
  thecolab.source_url: "https://fruitguys.co.nz/products/large-fruit-box"
  thecolab.allowed_domains: "fruitguys.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Nz Fruit Guys

Read [workplace](https://fruitguys.co.nz/products/large-fruit-box) or
[home](https://fruitguys.co.nz/products/fruit-box-for-home) fruit box
options from this folder.

```bash
python3 scripts/cli.py work --json
python3 scripts/cli.py home
```

- Report the NZD per-box price and exact GST label together. Use the
  size selector, which can differ from the tax basis shown in the cart
  shortcut. Keep piece counts and restrictions such as North Island only.
  No tax calculations, checkout prices or stock claims.
- Preserve the seasonal note. The mix can vary. Include the active holiday
  message when present. Its display end date is not a delivery date.
- Report selectable day labels separately from the general driver and courier
  FAQ. The FAQ can describe more days than are offered for a specific box.
  Times are Pacific/Auckland. Actual delivery and postcode coverage unknown.
- Keep `frequency_options` with the `renewal_note`. Null means the selector
  was absent. These are product labels and do not confirm a subscription.
- Include the URL and UTC retrieval time. Prices and seasonal descriptions
  are undated. `total` counts verified sizes. If `partial` is true, report
  `skipped_count` and the omitted options in `skipped`.

[Fruit Guys terms of service](https://fruitguys.co.nz/policies/terms-of-service)
cover use of the website, payment and delivery under New Zealand law.
No open or commercial data reuse permission was found. MIT covers code.
See [source notes](references/source-notes.md).

Fruit Guys robots.txt restricts certain collection filters and sorting URLs. The lookup reads product pages directly.
