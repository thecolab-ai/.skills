---
name: melbourne-demak-timber
description: "Read Melbourne, Australia retaining wall prices at Demak Timber for sleepers, posts, channels and accessories. Returns AUD single prices or ranges with published units and GST labels. No individual variant prices, stock or delivery quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Demak Timber"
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
  thecolab.source_url: "https://www.demak.com.au/shop/product-category/retaining-walls/"
  thecolab.allowed_domains: "www.demak.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Demak Timber retaining wall prices in Melbourne

Read one [Retaining Walls category page](https://www.demak.com.au/shop/product-category/retaining-walls/).
Follow the returned next page to see more sleepers, posts and accessories.

```bash
python3 skills/melbourne-demak-timber/scripts/cli.py
python3 skills/melbourne-demak-timber/scripts/cli.py --page 2 --json
```

- Quote the title, link, SKU when shown, AUD amount and exact selling
  unit. A null high_aud means one displayed price. Otherwise give both
  ends of the range. No mapping to individual lengths or options.
- A missing unit or GST label means unknown. Never infer tax treatment
  or a per-metre price. No stock, store availability or delivery check.
- Give the source URL and UTC retrieval time. Listing date unknown.
  Page totals include skipped cards. Report partial pages, skipped
  positions and titles. Paging completion means the last page was
  reached. The catalogue gives no overall product count. Order may change.
- Exit 2 covers invalid inputs or missing pages, 4 blocked or limited
  access, 5 network failure and 6 unverifiable catalogue structure.

© Demak Timber. The [privacy policy](https://www.demak.com.au/privacy-policy/)
covers personal information. [Shipping and returns](https://www.demak.com.au/about/shipping-returns/)
cover orders. No open licence or commercial reuse grant identified.
See [source notes](references/source-notes.md).
