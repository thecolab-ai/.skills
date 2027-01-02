---
name: nz-backstreet-bargains
description: "Search New Zealand fabric and remnant listings at Backstreet Bargains. Read NZD prices per metre, roll or item, fabric specifications, minimum order labels and online stock by option. Excludes length calculations, warehouse quantities and delivery."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Backstreet Bargains"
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
  thecolab.source_url: "https://www.backstreetbargains.co.nz/"
  thecolab.allowed_domains: "www.backstreetbargains.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Backstreet Bargains NZ fabrics

Use Python 3.10+ and public network access from the skill folder.

```bash
python3 scripts/cli.py search homespun
python3 scripts/cli.py search remnant --page 2 --json
python3 scripts/cli.py product classic-homespun-cotton-navy --json
python3 scripts/cli.py product remnant-plain-polar-fleece-navy
```

Search returns one page in site order. Accents and surrounding quotes are
optional. After a confirmed empty search, an internal apostrophe or hyphen
can trigger one simpler search. Use the actual query in the returned URL.
Matches can be broad. Report the
page number, returned count and total. Follow `next_page` until null for
a complete search. Results can move between requests. A page past the end returns an error. Report partial pages and name any skipped
cards or options. No verified entries on a nonempty page exits 6.

Use a returned handle for price and stock by product option. Handles can
contain outdated names. Use the actual product title. Quote any relevant
`meta.specifications` lines as printed for the product. Missing composition,
width, weight or other details are unknown. Keep the printed
price unit and any minimum order label separate. A remnant priced per item
can have a length label. A minimum expressed as a length can even
appear on rolls and buttons. Quote it as printed without converting units. A missing minimum is unknown. Keep in-stock,
backorder and purchasable flags distinct. No quantity is guaranteed.

Include the URL and UTC retrieval time. No publication or stock update
date is supplied. [Terms, sections 5 and 6](https://www.backstreetbargains.co.nz/terms)
describe NZD pricing, GST included for NZ retail, delivery excluded,
and possible price changes. © Backstreet Bargains. All rights reserved.

See `references/source-notes.md` and `scripts/provenance.py` for details.
`scripts/test_contract.py` runs offline and `scripts/smoke_test.py` checks
fixtures and a live listing against its linked product.

A confirmed empty first page exits 0 with `results: []`. Inconsistent results exit 6.
