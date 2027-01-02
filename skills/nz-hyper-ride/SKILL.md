---
name: nz-hyper-ride
description: "Check Hyper Ride New Zealand sports gear prices, stock and dispatch labels by size or variation on a product page. Includes NZD sale and struck-out prices. No delivery dates, store stock or checkout quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Hyper Ride"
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
  thecolab.source_url: "https://www.hyperride.co.nz/"
  thecolab.allowed_domains: "www.hyperride.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hyper Ride NZ product options

Use a canonical [Hyper Ride NZ](https://www.hyperride.co.nz/) product
link without tracking parameters. A final numeric option ID filters the
canonical product’s selector to that ID. Run from this skill directory.

```bash
python3 scripts/cli.py https://www.hyperride.co.nz/product/408772/converse-chuck-taylor-all-star-leather-hi-top-white --variation "US 7"
python3 scripts/cli.py https://www.hyperride.co.nz/product/471327/intex-tropical-fish-swim-ring-83cm-x-81cm-assorted --json
```

- An explicit empty options array with an intact selector gives no prices.
  Stock remains unknown. A missing selector or malformed option list fails.
- `--variation` matches a phrase of whole words in the option name. Keep
  all matching labels, including size systems. “US 1” also matches “US Kids 1”.
  An unlisted size is unknown.
- Quote the title, option label, current NZD price and stock message
  together. A single option can be unnamed. A missing stock message
  means unknown. A crossed-out `was_nzd` does not establish a price
  history. Price on application leaves both prices null.
- One product page, no paging. Totals include all options in the page
  selector. When partial, report skipped option names or positions and
  the count.
- Include the product URL and UTC retrieval time. The page has no stated
  inventory update time. Dispatch labels do not establish delivery timing,
  local store stock or eligibility for same-day delivery.
- Invalid links and package products exit 2. Access refusals exit 4,
  network failures 5 and unverified pages 6.

© Hyper Ride Limited. All rights reserved. The
[conditions of use](https://www.hyperride.co.nz/conditions-of-use)
state that prices are NZD including GST where applicable and can change
without notice. See also the [promotion terms](https://www.hyperride.co.nz/pages/terms-and-conditions).
No open licence identified. MIT applies to the code.
See [source notes](references/source-notes.md).

Hyper Ride’s robots.txt excludes /search but allows product pages.
