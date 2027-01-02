---
name: nz-synergy-hair
description: "For personal viewing, check Synergy Hair New Zealand sale listings by page for hair products and tools, current and regular NZD prices and offer labels. No salon stock or checkout pricing."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Synergy Hair NZ"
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
  thecolab.source_url: "https://www.synergyhair.co.nz/collections/sale"
  thecolab.allowed_domains: "www.synergyhair.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Synergy Hair NZ sale listings

For personal, non-commercial temporary viewing only. Run from this directory.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --page 2 --json
```

- Report product name, link, sale and regular listing prices in NZD,
  and any badges including online offer restrictions. Preserve “Sold out”
  where shown. A missing sold-out label leaves stock unknown. No checkout
  price, shipping, GST treatment or salon inventory is verified.
- Report the page, returned count, sale collection total, and any skipped
  card positions. One page is fetched per command. Use `next_page` until
  null for the last page. Listings and their order can change.
- Include the source URL and retrieval time in UTC. No product revision
  date or promotion end date is provided by the cards.
- Invalid input or a page past the end exits 2, denied access 4, upstream failure
  5 and unverifiable listings 6.

© Synergy Hair Ltd. The [terms of service](https://www.synergyhair.co.nz/policies/terms-of-service)
allow one temporary copy for personal, non-commercial viewing. They
prohibit modification, copying, transfer, public display, commercial use
and mirroring. Destroy downloaded materials when viewing ends. MIT applies
only to code. See [source notes](references/source-notes.md).

Page one needs a zero product count and either the “No products found” panel
or an empty grid with matching zero totals and viewed count. Stock is unknown.
