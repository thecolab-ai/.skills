---
name: au-krispy-kreme
description: "Look up Krispy Kreme Australia menu prices in AUD for doughnuts, dozens, celebration packs, bagels and drinks by name or section. Online listings before postcode selection only. No stock, delivery quotes or orders."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Krispy Kreme Australia"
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
  thecolab.source_url: "https://www.krispykreme.com.au/products"
  thecolab.allowed_domains: "www.krispykreme.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Krispy Kreme Australia menu prices

Read the [Australian online menu](https://www.krispykreme.com.au/products)
from this directory. Use a case-insensitive name fragment or exact
section, or both. Exact names come first. Matching ignores trade marks,
accents, quotes and dash styles, and treats & as “and”.

```bash
python3 scripts/cli.py --name "Pick Your Own Dozen"
python3 scripts/cli.py --section Doughnuts --name "Original Glazed" --json
```

Report the section, name, AUD price, any From or Special Price qualifier,
pack label if present, product link, retrieval time in UTC and unknown
menu date. Keep any same-day menu wording (`order_label`) with the price.
It describes the order channel only. A missing label does not mean a single item. A From amount
is a starting price. No postcode or store is selected. Prices can vary
and have no verified expiry. No stock, delivery, ordering or savings
claims. Include the total, returned count and any named omissions.

A section with a published count of zero and an empty grid returns no items.
A missing grid or a count mismatch exits 6. Exit 2 means invalid input or no match in a populated selection, 4 blocked, 5 network failure,
6 changed data or no verified match with missing listings.
Use one lookup at a time and allow at least ten seconds between requests
([robots.txt](https://www.krispykreme.com.au/robots.txt)).
See [source notes](references/source-notes.md).

© Krispy Kreme. [Terms and conditions](https://www.krispykreme.com.au/terms-and-conditions)
permit temporary copies for personal viewing or procuring products.
Use only for personal viewing. Other use, including reproduction,
modification, distribution or commercial exploitation, requires prior
written permission. No menu content bundled.
