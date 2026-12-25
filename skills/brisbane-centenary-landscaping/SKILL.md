---
name: brisbane-centenary-landscaping
description: "Look up Brisbane, Australia landscape supply prices and stock labels for Centenary mulch, garden soil, sand and rock on the first category page. Shows bag, square metre, cubic metre or tonne prices. No delivery estimates or branch stock."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "retail"
  thecolab.source_owner: "Centenary Landscaping Supplies"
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
  thecolab.source_url: "https://centenarylandscaping.com.au/product-category/"
  thecolab.allowed_domains: "centenarylandscaping.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Centenary Landscaping Supplies Brisbane

Read the public catalogue of [Centenary Landscaping Supplies](https://centenarylandscaping.com.au/). Choose `mulch` for mulch and bark, `soil` for garden soils, `sand` for sands or `rock` for bulk rock and stone. Some cloud servers time out. Use a home connection if needed.

```bash
python3 skills/brisbane-centenary-landscaping/scripts/cli.py mulch
python3 skills/brisbane-centenary-landscaping/scripts/cli.py rock --json
python3 skills/brisbane-centenary-landscaping/scripts/cli.py soil --json
python3 skills/brisbane-centenary-landscaping/scripts/cli.py sand
```

Only the first page is supported. Return the material name, price, printed unit, product link and stock label together. AUD is inferred from the Australian storefront. Keep tonnes, square metres, cubic metres and bags distinct. Bag size is unknown unless specified. The stock label is from listing metadata, with no confirmation of branch quantities or availability. Excludes freight, checkout, calculations and advice.

Cite the category URL and UTC retrieval time. The page has no verified effective date (`latest_data` is null). Report `returned`, `total` and `omitted`. If `partial` is true, report the names in `skipped` for first-page listings that could not be verified. The omitted count includes those listings and any later pages. Withhold prices marked hidden or struck through in the markup. No usable prices gives exit 6.

When the category has more than 20 products, `paging_finished` is false and later products are excluded. `next_page` is always null. A category page showing `0 products` exits 0 with no results. Stock is still unknown. Exit 2 for invalid input or 404, 4 for blocks or rate limits, 5 for network errors, 6 for inconsistent, unsupported or incomplete pages.

The [terms of trade](https://centenarylandscaping.com.au/terms/) reserve intellectual property rights in goods and working documents in clause 13. No open licence or commercial reuse grant identified. Check permission for your use. [robots.txt](https://centenarylandscaping.com.au/robots.txt) lists `Disallow: /page/*/`. This skill skips pagination and rejects page numbers other than 1. Check that your use is allowed.
See [source notes](references/source-notes.md).

Robots.txt excludes /page/*/ and cart links. Only the first category page is read.
