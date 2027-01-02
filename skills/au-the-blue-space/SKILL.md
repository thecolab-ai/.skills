---
name: au-the-blue-space
description: "Search The Blue Space Australia for bathroom and renovation products. Read listed and comparison prices in AUD for each size, side or finish and SKU. No stock, delivery, custom quotes or checkout discounts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "The Blue Space"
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
  thecolab.source_url: "https://www.thebluespace.com.au/"
  thecolab.allowed_domains: "www.thebluespace.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# The Blue Space Australia

Find a bathroom or renovation product by title or SKU. Use its handle to
read the public price for each listed combination of options.

```bash
python3 skills/au-the-blue-space/scripts/cli.py search vanity --limit 3
python3 skills/au-the-blue-space/scripts/cli.py product timberline-swift-wall-hung-vanity-with-ceramic-top
python3 skills/au-the-blue-space/scripts/cli.py product bao-bon-1700mm-back-to-corner-bath --json
```

- Predictive search returns up to five suggestions by default (limit 1–10).
  No paging or known total. A missing result leaves availability unknown.
  When present, `suggested_options` gives option titles and variant links.
  Confirm the exact SKU and price with `product`.
- Quote the variant URL, SKU, options and listed AUD price together.
  Default Title is the storefront placeholder for an unnamed option.
  Missing SKUs and comparison amounts stay null. The comparison field
  does not establish a former selling price. Do not apply discounts.
- The selling unit is unknown in the feeds. Tile prices may be per box.
  Check the linked listing before quoting a price per tile or square metre.
  A verified zero is a listed amount. Sample packs can still incur shipping.
- Product totals use the larger published variant count, excluding
  custom selections. Quote only verified pairs. Report skipped names and
  counts when partial. Stock, freight, checkout promotions and lead times
  are unknown. Both commands take `--json`.
- Include the source URL and UTC retrieval time. The storefront can regenerate timestamps on request. Product and price update dates are unknown.
- No suggestions exits 0. Exit 2 indicates invalid input or a missing product, 4 blocked or rate limited,
  5 unavailable and 6 unverifiable data. Observe `retry_after`.

[The Blue Space terms](https://www.thebluespace.com.au/pages/terms-and-conditions)
state Australian prices include GST where applicable. Except as allowed by
the Copyright Act 1968 (Cth), reproduction, adaptation, public presentation
or transmission requires prior written consent. Link to the product page
and check permission for your use. See [source notes](references/source-notes.md).
