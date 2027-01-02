---
name: nz-avo-tree
description: "Check New Zealand avocado box prices from The Avo Tree. Find Hass, Reed and GEM box labels, one-off and subscription prices including GST, stock and season labels and the shop banner. No ordering or delivery quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "The Avo Tree Limited"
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
  thecolab.source_url: "https://theavotree.co.nz/shop-avocados/"
  thecolab.allowed_domains: "theavotree.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# The Avo Tree

Read [Shop Avocados](https://theavotree.co.nz/shop-avocados/) for New Zealand
retail prices. Omit the query for all avocado boxes including unavailable ones.
Search words match the box label. Weights such as `5kg` or `220 g` also
match the printed box details. Numbers in labels
match whole numbers. Gift vouchers are excluded.

```bash
python3 scripts/cli.py --query "Hass Seconds"
python3 scripts/cli.py --query Reed --json
python3 scripts/cli.py --query "Mini Hass"
python3 scripts/cli.py --query "5kg seconds"
```

- Quote the title, box details and NZD prices including GST per box.
  Keep the wording around a weight, which may be approximate or per fruit.
  Keep one-off and subscription prices separate, even when equal.
  A dollar amount in the box name or a crossed-out price may differ
  from the current offer. Never apply the subscription badge again.
- Report the listing state and any season badge together. “Shop now” is
  a button label. Availability, stock counts and final charges are unknown.
  Keep the shop banner verbatim. It may omit a year and does not confirm
  dispatch for a specific order. Dates refer to New Zealand local time.
- Give the link and UTC retrieval time. The shop supplies no price date,
  so freshness is unknown. Report any skipped cards with partial results.
  A verified voucher-only list has zero boxes. A grid without verifiable cards exits 6. No matching title in a populated list exits 2. A blocked request exits 4, network failure 5
  and an unverifiable listing 6.

The [terms of use](https://theavotree.co.nz/terms-of-use/) specify NZD
and GST-inclusive fruit prices and disclaim any warranty of website accuracy.
No open licence identified. See [source notes](references/source-notes.md).
