---
name: canterbury-akaroa-salmon
description: "Look up New Zealand Akaroa Salmon online prices in NZD and size-specific availability flags for fresh and smoked salmon in Canterbury, with shop notices. No in-store stock, order or delivery date."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "akaroa"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Akaroa Salmon"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://akaroasalmon.co.nz/products.json"
  thecolab.allowed_domains: "akaroasalmon.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Canterbury Akaroa Salmon

For private, noncommercial use. Run from this directory.

```bash
python3 scripts/cli.py whole
python3 scripts/cli.py "cold smoked" --json
python3 scripts/cli.py manuka
python3 scripts/cli.py "cold slices 500 g"
```

Omit the filter for all products. Search a title fragment or combine title
words and a printed size in any order. Separated terms must match whole
words. Matching ignores case, macrons,
quotes and dash style. A title match returns all readable variants.
Size searches return matching options, including equivalent labels such as
500g and 0.500kg. Match a range by both endpoints, for example 700–900g
or 0.7–0.9kg. Keep the printed range or pack wording in the answer.
A matching zero on the feed and shop page exits 0. Stock remains unknown.
Report partial results with the skipped count and names.
Report the shop notices first, even when a variant has a positive online flag.
Preserve qualifiers like approximate weights, ranges and multi-packs. Use the
product title alongside any generic or unitless option. Prices are NZD per
listed variant. A positive flag may allow backorders. The shop can close
orders separately. No stock quantities, dispatch dates or delivery quotes.

JSON includes the [catalogue](https://akaroasalmon.co.nz/products.json)
and [shop](https://akaroasalmon.co.nz/collections/all) URLs, total and matched
products, paging completeness, undated shop notices and UTC retrieval time.
The storefront can regenerate timestamps on request. Product and price update dates are unknown.
Exit codes are 2 for invalid or unmatched queries, 4 for blocks, 5 for fetch
failures and 6 for unverifiable data including a missing shop notice.

[Akaroa Salmon terms](https://akaroasalmon.co.nz/policies/terms-of-service)
prohibit downloading, modifying, transmitting or otherwise using website
material for public or commercial purposes. See [source notes](references/source-notes.md).
