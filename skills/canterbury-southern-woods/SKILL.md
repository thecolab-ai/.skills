---
name: canterbury-southern-woods
description: "Search Southern Woods Tree Nursery near Christchurch, New Zealand and read pot sizes, plant grades, NZD retail and bulk prices, online stock and preorder notices. No trade prices, freight quotes or orders."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Southern Woods Tree Nursery"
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
  thecolab.source_url: "https://www.southernwoods.co.nz/buy-plants-online/"
  thecolab.allowed_domains: "www.southernwoods.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Southern Woods plant prices

Search the [Southern Woods catalogue](https://www.southernwoods.co.nz/buy-plants-online/)
and use a returned slug for a plant. Run from this directory.

```bash
python3 scripts/cli.py search apple --json
python3 scripts/cli.py search apple --page 2 --json
python3 scripts/cli.py plant apple-braeburn
python3 scripts/cli.py plant cordyline-australis --json
```

Search returns one page of names, common names where listed, slugs and links. Report page number, pages,
returned count and total. If `paging_complete` is false the response covers
only part of the list. Read other pages with `--page` for a complete search.
The nursery may match just one word or include related items or accessories.
Check the returned names before describing a match. Only plant pages with
pot sizes or an explicit nursery notice are supported.

On plant pages, `meta.common_name` and `meta.growth` give the nursery’s
published name and growth estimates where shown. Distinguish the plant’s
estimated mature height from the grade sold.

For each pot size preserve the rootstock, grade if given, NZD price each,
bulk thresholds and availability message. Quote a preorder with its stated
timing even if the shop accepts backorders. A missing stock label means
unknown. A nursery notice instead of size options gives no price.
No confirmed inventory, checkout or trade account information is available.

Cite the source URL and UTC retrieval time. Search has no update date.
For plants `latest_data` is the product page modification timestamp. Price
and stock update times are unknown. Report named skips if partial.
Exit 2 means invalid input, an unknown plant slug or an out-of-range page, 4 blocked or rate limited, 5 fetch
failure, and 6 unsupported or unverifiable data.

Under the [terms and conditions](https://www.southernwoods.co.nz/terms-and-conditions/)
retail prices include GST and exclude freight unless agreed otherwise. Prices
can change without notice. The nursery confirms availability separately.
No open content licence was identified. See [source notes](references/source-notes.md).

A verified empty listing exits 0. No products listed for this search. Stock unknown.
