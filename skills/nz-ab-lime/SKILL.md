---
name: nz-ab-lime
description: "Look up AB Lime prices in Winton, Southland, New Zealand for agricultural lime by tonnage, bagged lime by bag size, Knaprock, blending and bagging charges. Includes published Christmas and New Year dispatch hours when available. Ex-GST list only, no quotes, orders or cost calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "southland"
  thecolab.place: "winton"
  thecolab.category: "farming"
  thecolab.source_owner: "AB Lime Limited"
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
  thecolab.source_url: "https://ablime.co.nz/lime-and-blends/price-list"
  thecolab.allowed_domains: "ablime.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# AB Lime prices in Southland

Read [AB Lime's price list](https://ablime.co.nz/lime-and-blends/price-list) for Winton agricultural lime, bagged products and separate charges.

```bash
python3 scripts/cli.py --query "Ag Lime"
python3 scripts/cli.py --query "25 kg" --json
python3 scripts/cli.py --query "phosphate" --json
```

Omit `--query` to see both tables. Search matches part of a name, band or both together, ignoring case. “Ag Lime” and “AgLime” include bulk and bagged products. Try `25kg` or `40 kg` for a specific size. Distinguish bagging charges from bagged product prices.

Counts cover each readable product band separately and each charge once. A two-part charge stays together. If `meta.partial` is true, report `skipped_count` and the labels in `skipped`.

- Report the band, full price and any asterisk with the rebate terms in `meta.notes`. Prices exclude GST. Dollars are presumed NZD. Preserve “per tonne” even for a bag size. Pallet and bulk bag charges have no explicit unit.
- Give the source link and UTC retrieval time. The product list date (`meta.latest_data`) is local to New Zealand. Separate charges have an unknown effective date (`null`). Delivery costs, availability and individual rebates are unknown.
- Quote the heading and relevant days from `meta.holiday_hours` together. These seasonal hours apply only to the period shown. A null value gives no information about dispatch hours.
- The [terms of trade](https://ablime.co.nz/assets/Terms-of-Trade-March-2015.pdf) cover supply and credit. Clause 5.1 bases the purchase price on a quotation or written notification. No open licence was identified. Check permission for reuse. The reader does not follow order links or calculate a quote.

See [source notes](references/source-notes.md) for parsing and freshness limits.
