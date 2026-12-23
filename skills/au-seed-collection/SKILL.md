---
name: au-seed-collection
description: "Look up Australian seed packets and bulk prices, stock, germination and listed sowing months by climate zone at The Seed Collection using a product link. No location inference or planting advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "retail"
  thecolab.source_owner: "The Seed Collection Pty Ltd"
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
  thecolab.source_url: "https://www.theseedcollection.com.au/"
  thecolab.allowed_domains: "www.theseedcollection.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# The Seed Collection Australia

Supply the hyphenated product slug or its full clean link. Case can vary. Only seed
products with a packet label, current AUD offer, germination guide and
five-zone chart are supported. One read per product, no paging. Leave
at least one second between requests as specified in robots.txt.

```bash
python3 skills/au-seed-collection/scripts/cli.py Tomato-Green-Zebra
python3 skills/au-seed-collection/scripts/cli.py lettuce-parris-island-cos --json
python3 skills/au-seed-collection/scripts/cli.py https://www.theseedcollection.com.au/tomato-indigo-rose
```

Return all listed packets with SKU, pack size, AUD price per pack, metadata
availability and price validity date. Only the default stock state can be
checked against the visible label. Other rows have null displayed_stock.
For a packet with quantity breaks, only the one-packet price is returned.
Delivery restrictions, cost, checkout
availability and stock counts are unknown.

JSON meta gives the product code, packet count, canonical URL, UTC retrieval
time, sowing depth, approximate germination time at the listed soil
temperature and months ticked on the site's chart. No ticks means no months
marked in that row. No update date or price validity time zone is given.
Expiry is checked against the UTC date. Preserve the site's zone names.
Do not infer a local zone or turn these fields into advice.

Exit 2 invalid input or missing product, 4 blocked, 5 network failure,
6 expired, changed, inconsistent or unsupported page.
[Terms of use](https://www.theseedcollection.com.au/terms_of_use) prohibit
reproduction outside the copyright notice. No open licence identified.
Keep lookups to facts. See [source notes](references/source-notes.md).
