---
name: canterbury-kiwigas
description: "Look up New Zealand KiwiGas LPG refill and cylinder purchase prices by size, depot addresses and listed hours at Islington (Christchurch) and Rangiora in Canterbury, including surcharge warnings. No delivery quotes, swaps, stock or orders."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "KiwiGas"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://kiwigas.co.nz/lpg-gas-refill-islington-christchurch/"
  thecolab.allowed_domains: "kiwigas.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# KiwiGas LPG bottle prices in Canterbury

Use the [Islington](https://kiwigas.co.nz/lpg-gas-refill-islington-christchurch/)
or [Rangiora](https://kiwigas.co.nz/lpg-gas-refill-rangiora/) depot list.
Each read returns all published sizes from one page. Christchurch selects
Islington. The station header supplies `meta.address` and `meta.hours` when
recognised. Quote the hours as listed. Only Saturday has an explicit day
label. Sunday, holiday hours and current opening status are unknown.

```bash
python3 scripts/cli.py islington
python3 scripts/cli.py rangiora --json
```

Keep depot, bottle size in kg, refill or purchase, NZD price per bottle
and any footnote together. Sale bottles are reconditioned, certified and
filled except for the marked new bottle. Refills include GST. The purchase
table does not state GST separately. The [domestic supply terms](https://kiwigas.co.nz/domestic-terms-and-conditions/)
say prices include GST unless stated otherwise.

Always report the [variable surcharge](https://kiwigas.co.nz/temporary-variable-surcharges/).
KiwiGas warns it applies to invoices and reviews it weekly. The refill
table specifically flags 45 kg. The surcharge amount, final price and
stock are unknown. No delivery, swap, rental or address quotes.

Price dates are unknown. The delivery offer dates apply only to delivery.
Cite the depot URL and UTC retrieval time. If partial, name the skipped
entries and any `unreadable_sections`. Avoid inferring their prices. See [source notes](references/source-notes.md).

© KiwiGas. All rights reserved. No open licence or commercial reuse
permission identified. [robots.txt](https://kiwigas.co.nz/robots.txt)
signals reference use and no AI training. For GPTBot, robots.txt disallows
automated access to this path. Check that your use is allowed.
