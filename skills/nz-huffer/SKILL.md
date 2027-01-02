---
name: nz-huffer
description: "Look up Huffer New Zealand outlet clothing by style, colour and size, with listed NZD prices, comparison prices and online availability per size. Excludes regular collections, checkout promotions and store inventory."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Huffer"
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
  thecolab.source_url: "https://www.huffer.co.nz/collections/outlet"
  thecolab.allowed_domains: "www.huffer.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Huffer NZ outlet

Run from the skill folder. Uses the public [outlet](https://www.huffer.co.nz/collections/outlet)
and its matching product feed. No login.

```sh
python3 scripts/cli.py --style "slim ankle" --colour black
python3 scripts/cli.py --style "basic" --colour navy --size 12 --json
```

Supply a title substring, an exact colour or an exact size label. Filters
combine and ignore case, accents, quotes and dash styles. A style can use
1/4 or ¼, women's or WMNS, and spaces for slash separators. A slash
at either end of a fragment is literal. Size accepts one size, XXL and
XXXL for ONE, 2XL and 3XL. Quote the printed labels.
Every row is one variant, including sold-out sizes. Read the availability
flag for that specific size. Report the total variants and product count,
source link, feed timestamp with its offset and UTC retrieval time.
Use the variant SKU to identify a specific size. Report ONLINE ONLY when
`online_only_tag` is true. Its absence says nothing about store stock.

Prices are NZD. The Shopify comparison field can be absent, even in this
collection. Do not infer price history, a saving, promotion eligibility,
shipping, branch stock or quantity. The variant timestamp can refresh on access.
The offer period and stock check time are unknown.
If `partial`, give `skipped_count` and the names in `skipped`. The product
count covers the collection and the variant count covers verified rows.
An unmatched query exits 2 on a complete listing or 6 if rows were skipped.
A block, network failure or unverifiable collection exits 4, 5 or 6 respectively.

## Terms

[Huffer's terms](https://www.huffer.co.nz/pages/terms-conditions) cover
online purchases, delivery, exchanges, returns and promotions. Huffer
reserves rights. No open licence or commercial reuse grant identified.
Check permission before reuse. MIT covers the code.
See [source notes](references/source-notes.md).

A verified empty listing exits 0 and includes a coverage warning.
