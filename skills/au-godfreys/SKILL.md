---
name: au-godfreys
description: "Search Godfreys Australia by model, keyword or SKU for vacuum cleaners, bags, filters, spare parts and floor care equipment. Read AUD prices, sales and sold-out labels. No fit checks or branch stock."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Godfreys"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.godfreys.com.au/"
  thecolab.allowed_domains: "www.godfreys.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Godfreys Australia product search

Look up [Godfreys](https://www.godfreys.com.au/) products with a short
phrase, SKU or model number. Quote multi-word searches. The search strips
macrons and quotation marks and converts typographic dashes to hyphens.
Report the submitted term from `meta.query`.

```bash
python3 skills/au-godfreys/scripts/cli.py CD1203
python3 skills/au-godfreys/scripts/cli.py 32201980 --json
python3 skills/au-godfreys/scripts/cli.py hepa --page 2 --json
python3 skills/au-godfreys/scripts/cli.py hepa --page 3
python3 skills/au-godfreys/scripts/cli.py FlexiVac
```

Search can return related or unrelated products. A match cannot confirm
fit. Quote the full title, product link, AUD price, sale comparison and any
Pre-order or Sold out label. Missing availability means unknown.
No store stock, sale dates, member prices, pickup or shipping quotes.

Each request reads one page of up to 24 listings. Use --page from 1 to 250.
JSON meta gives total hits, rows returned, current page, page count,
next page, UTC retrieval time, source URL and null listing date.
`availability_counts` gives the site's In stock and Out of stock filter
counts across all pages when they agree with the total. These counts
cannot establish availability for a particular item or shop.
Preserve encoded product links as returned. Report partial pages with the
skipped count, one-based positions and any readable titles in `skipped`. Unverified or repeated
links are omitted. paging_complete means this is the last page. Earlier pages are separate
and results can move. Verified zero matches exit 0. Exit 2 covers invalid searches and out-of-range
pages, 4 blocked or limited access, 5 network failure and 6 changed data.

[Godfreys terms](https://www.godfreys.com.au/policies/terms-of-service)
reserve image copyright and require express written permission for use of
images. No images returned. No open licence stated. See [source notes](references/source-notes.md).

Robots.txt restricts sorted and filtered collection URLs, outside this product search.
