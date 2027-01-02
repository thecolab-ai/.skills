---
name: otago-farmers-market
description: "Find vendors by category at Otago Farmers Market in Dunedin, New Zealand. List the market’s category filters or look up vendor names and profile links for produce, bakery and other tags. No weekly attendance, stock, price or payment guarantees."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago"
  thecolab.place: "dunedin"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Otago Farmers Market Trust"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://otagofarmersmarket.org.nz/vendors"
  thecolab.allowed_domains: "otagofarmersmarket.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Otago Farmers Market

From this folder, list the directory filters or get the profiles under one
exact label. Case is ignored. Vendor searches follow all pages for that tag.

```sh
python3 scripts/cli.py
python3 scripts/cli.py --category 'Primary Produce' --json
```

Include the directory URL and UTC retrieval time. The market gives no data
date. Report vendors as listed under that category. Tags can be incomplete.
Attendance on a particular Saturday in Dunedin (Pacific/Auckland), products in
stock, prices and payment options remain unknown. An empty category is an
error and cannot establish that no vendor offers something.

The Trust's [terms of trade](https://otagofarmersmarket.org.nz/information/terms-and-conditions)
describe vendor selection and trading policy. No open licence or commercial
reuse permission for the directory was found. Link to the public profiles and
check with the Trust before reuse. See [source notes](references/source-notes.md).
