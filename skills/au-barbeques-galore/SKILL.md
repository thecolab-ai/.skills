---
name: au-barbeques-galore
description: "Check Australian Barbeques Galore grill prices and published specifications by product link, including dimensions, hood heights, fuel, burners, cooking area, warranty and kit contents where listed. No stock, installation or fit advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Barbeques Galore"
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
  thecolab.source_url: "https://www.barbequesgalore.com.au/"
  thecolab.allowed_domains: "www.barbequesgalore.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Barbeques Galore Australia

Use the exact grill slug or clean product link for one public read.
A trailing slash is accepted. Supports a key feature panel with either a
dimensions table or a documented barbecue and cart kit. Default product
only, no colour switching, search or pagination.

```bash
python3 skills/au-barbeques-galore/scripts/cli.py ziggy-classic-twin-grill-lpg-bbq-gunmetal-grey
python3 skills/au-barbeques-galore/scripts/cli.py beefmaster-premium-t-series-6-burner-built-in-bbq --json
python3 skills/au-barbeques-galore/scripts/cli.py https://www.barbequesgalore.com.au/products/ziggy-elite-triple-grill
```

Read JSON meta for name, SKU, AUD price and comparison price if shown,
source URL, retrieval time in UTC and count of selected rows. Report
`skipped_count` and `skipped` for partial specifications. No listing
update date. The comparison amount does not establish a past sale price.
Stock is unknown. A hidden out-of-stock message can coexist with an
available tag on these pages.

Results include key features and the dimensions group with source units
(typically mm), plus selected fuel, construction, warranty and package fields.
Shipping sizes and weights refer to cartons. Keep conversion notes with
the listed fuel, including any missing requirements.
Preserve headings and units. A size label can include measurements
missing from the detailed table. A hood height may only apply to a
head unit. Do not infer missing dimensions, clearances, installation or
fuel compatibility. Missing labels mean unknown.

Exit 2 invalid input or 404, 4 blocked, 5 network failure, 6 changed,
inconsistent, incomplete or unsupported page.

[Website terms, section 10](https://www.barbequesgalore.com.au/policies/terms-of-service)
allow lawful personal or business shopping use, prohibit interference
and restrict reuse of materials without permission except as allowed
by law. Limit lookups to facts. No open licence identified.
See [source notes](references/source-notes.md).

The store’s robots.txt restricts sorted, combined-tag and multi-filter collection URLs, outside this product lookup.
