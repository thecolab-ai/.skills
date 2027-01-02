---
name: nz-evo-cycles
description: "Check an Evo Cycles New Zealand product URL for showroom and logistics centre stock indicators by size or colour for bikes and accessories. Includes low stock flags. Excludes prices, quantities, reservations and pickup guarantees."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Evo Cycles"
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
  thecolab.source_url: "https://www.evocycles.co.nz/"
  thecolab.allowed_domains: "www.evocycles.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Evo Cycles NZ store stock

From the skill folder, use Python 3.10+ and public network access.
Supply one direct product link without tracking parameters.

```bash
python3 scripts/cli.py https://www.evocycles.co.nz/Product/602575/evo-starter-12-red --store Hamilton
python3 scripts/cli.py https://www.evocycles.co.nz/Product/654222/merida-big-nine-200-matt-grey --store Logistics --json
python3 scripts/cli.py https://www.evocycles.co.nz/Product/654222/merida-big-nine-200-matt-grey --store Queenstown --code 654223
```

- Without filters, read every variation and location on this product page.
  Use `--store` for part of a location name ignoring case, and `--code` for
  an exact variation ID returned by this lookup. The product ID in the URL
  identifies the whole product. Unknown filters return an error.
- Keep the size or colour label and location with the status. The site shows
  a green tick for stock, a red cross for no stock, or a Low Stock label.
  A logistics centre is a warehouse. Keep the warehouse notice where
  given. A null notice means no assembly information in the table. Never
  promise showroom availability, assembly, pickup or exact quantities.
- Include the product URL, UTC retrieval time and matched versus total
  published rows. Report skipped rows and any missing locations separately
  when partial. Missing locations have no row and are outside the total.
  Rows with unreadable location or variation labels count as skipped.
  If a partial table has no verified match, report stock as unknown.
  This is one undated page. Some connections can
  return HTTP 403. A block or missing table means availability is unknown.

[Evo Cycles policies](https://www.evocycles.co.nz/policies) discuss fair
trading including stock representations and the privacy of personal
information. No open licence was identified. Check permission before reuse.

See `references/source-notes.md` and `scripts/provenance.py` for details.
`scripts/test_contract.py` runs offline and `scripts/smoke_test.py` checks
a fixture and one live product.
