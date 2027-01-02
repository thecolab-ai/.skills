---
name: nz-knit-world
description: "Check Knit World NZ’s New Zealand Made yarn collection by title or shade code for NZD prices, online availability and listed ball size, length and fibre content. No shop stock, dye lot or restock guarantees."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Knit World NZ"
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
  thecolab.source_url: "https://knitting.co.nz/collections/yarns-new-zealand-made"
  thecolab.allowed_domains: "knitting.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Knit World NZ

Find variants from Knit World's [New Zealand Made collection](https://knitting.co.nz/collections/yarns-new-zealand-made).
Run from this directory.

```sh
python3 scripts/cli.py --yarn Ashford --shade 804
python3 scripts/cli.py --yarn "Rimu 8ply" --shade R01 --json
```

- Supply a yarn title fragment, a shade code or label fragment, or both.
  Matching ignores case, accents, quotes and dash styles. Titles accept
  8 ply, 8-ply and 8ply interchangeably. Coverage includes any kits
  the retailer lists here. Collection membership is the seller's classification.
- Keep the title, complete shade wording and variant URL together. Prices
  are NZD per listed variant. Quote `ball_size_label`, `length_label` and
  `fibre_label` where present. Keep units, approximate wording and hank
  labels. Length may already appear in the size line. Missing size or
  shade is unknown. A kit can include other items.
- The online flag cannot establish store stock, quantity or dye lot.
  Treat any restock wording as unverified seller text. Keep ambiguous
  dates as written. Include the UTC retrieval time and source link.
  Variant timestamps with offsets can refresh on access. Price dates unknown.
- The displayed collection count must match a single feed page. Counts
  cover all products, verified variants before filtering and returned
  variants. If `partial`, report `skipped_count` and names in `skipped`.
  An explicit no-match message, zero count and empty feed together
  confirm zero products. Invalid input or a miss in a verified collection
  exits 2. Blocks exit 4, network errors 5 and unverifiable data or a
  miss with skipped records 6.

## Source and terms

Copyright Knit World NZ. Its [terms page](https://knitting.co.nz/pages/terms-conditions)
showed a heading without substantive terms when checked. No open licence
or commercial reuse permission identified. Check permission for reuse.
See [source notes](references/source-notes.md).
