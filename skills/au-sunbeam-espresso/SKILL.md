---
name: au-sunbeam-espresso
description: "List Sunbeam Australia espresso machine models and AUD prices or look up dimensions, weight, wattage, tank size, cord length, group head, pump pressure and heating system. Personal non-commercial use only. No stock or retailer offers."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Sunbeam Australia"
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
  thecolab.source_url: "https://www.sunbeam.com.au/kitchen-home/coffee-machines/espresso-coffee-machines"
  thecolab.allowed_domains: "www.sunbeam.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Sunbeam Australia espresso machines

Use the [espresso category](https://www.sunbeam.com.au/kitchen-home/coffee-machines/espresso-coffee-machines)
for a model list or supply a model number for its measurements. Spaces,
quotes and dashes in copied model numbers are ignored.

```bash
python3 scripts/cli.py
python3 scripts/cli.py EAP8500BK --json
python3 scripts/cli.py EMM2900SS
```

- Show the AUD catalogue price, model number, listing labels, product
  link and UTC retrieval time. Labels such as “Coming Soon” matter.
  Stock, GST basis, revision dates and retailer prices are unknown.
- Keep dimensions in printed order. Axis order is unspecified.
  Keep “Weight” and “Net / Gross Weight” separate even if they differ.
  Never infer a shipping weight. Preserve wattage ranges and tank units.
  Keep “Capacity / Size” separate from “Water Tank”. Only quote pump
  pressure with explicit units. A missing, conflicting or unreadable field is unknown.
- Report the advertised total, returned count, paging status and any
  partial results. Cite skipped model codes or one-based positions, unread count and
  unknown fields when present. An incomplete miss is unverifiable.
  This covers the espresso category only, including colour variants.
- Exit 2 indicates invalid input or no match in a populated category, 4 blocked or rate limited,
  5 network failure and 6 changed or unverifiable data.

© Newell Australia Pty Ltd or its affiliates. The
[Australian terms of use](https://www.newellbrands.com/terms-of-use-en-au)
permit a temporary copy on one computer for personal, non-commercial
use. Redistribution, republication, retransmission and commercial
exploitation require written consent. MIT applies to the code.
See [source notes](references/source-notes.md).

Only the category’s explicit empty message on the first page confirms no models. A missing or zero count alone exits 6.
