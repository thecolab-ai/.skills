---
name: nz-ribbon-rose
description: "Check a Ribbon Rose New Zealand craft product URL for yarn shades and other options, SKUs, GTIN barcodes, NZD prices and listed online availability. No stock counts or dye lots."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "The Ribbon Rose"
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
  thecolab.source_url: "https://www.ribbonrose.co.nz/"
  thecolab.allowed_domains: "www.ribbonrose.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# The Ribbon Rose NZ

Use a [shop](https://www.ribbonrose.co.nz/) product URL from this folder.
The base URL covers all options. Keep a single `?optionid=NUMBER` to
select that exact option. Other parameters are unsupported. To narrow
the results further, use part of an option name or SKU, ignoring case,
accents, quotes and dash style. For GTINs, enter the exact digits including
leading zeros, without punctuation.

```bash
python3 scripts/cli.py https://www.ribbonrose.co.nz/product/34740/dmc-happy-chenille --find 'Fairy Dust'
python3 scripts/cli.py https://www.ribbonrose.co.nz/product/20391/dmc-babylo-crochet-cotton-size-10 --find 822 --json
python3 scripts/cli.py https://www.ribbonrose.co.nz/product/10939/dmc-happy-cotton --json
python3 scripts/cli.py https://www.ribbonrose.co.nz/product/10939/dmc-happy-cotton --find 077540966233 --json
```

- Report the full shade or option name, SKU and GTIN if available, option URL,
  listed stock, price in NZD per stated unit and UTC retrieval time.
  The shop includes GST unless stated otherwise. Item update times,
  dye lots, quantities and pickup availability are unknown.
- State the number returned, total product options and any skipped
  records. A partial response lists conflicting, duplicate or unpaired
  records by option ID or source position. A missing match on a partial
  page is inconclusive.
- Exit 2 means invalid input or no match among published options. An empty option list exits 6. Access limits return 4,
  network errors 5 and unsupported or unverifiable data 6.

See the [conditions of use](https://www.ribbonrose.co.nz/pages/conditions-of-use)
and [source notes](references/source-notes.md). © Brook Cherith Ltd.
All rights reserved. No open data licence identified. MIT covers code only.
