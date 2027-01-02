---
name: au-adore-beauty
description: "Browse Adore Beauty Australia Offers and Clearance by page for cosmetics, skincare, haircare and fragrance. Read displayed AUD prices, ranges and crossed-out prices with a page-local keyword filter. No stock, shade, voucher or checkout verification."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Adore Beauty"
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
  thecolab.source_url: "https://www.adorebeauty.com.au/c/specials/offers.html"
  thecolab.allowed_domains: "www.adorebeauty.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Adore Beauty Australia offers

Read one page of the Australian store's Offers or Clearance listings. Run
from this folder. For example, filter for a brand on the first Offers page
or products with foundation in the name on the second Clearance page.

```bash
python3 scripts/cli.py offers --query Clinique --json
python3 scripts/cli.py clearance --page 2 --query foundation
```

Omit `--query` to read all cards on the requested page. Omit `--json` for text.

- Report the page number, returned matches, page size and store's unfiltered
  total. A keyword matches a substring on that page only,
  ignoring case, accents, quotes and extra whitespace. Dashes match spaces.
  Dotted initials such as M.A.C also match MAC.
  No match on a readable, populated page exits 2. A missed match with skipped cards exits 6.
- Use `next_page` for another page when needed. `paging_complete` indicates
  the final advertised page. `partial` means this page contains only part
  of the list or cards were skipped. Report the skipped count and warning
  with card numbers. Some advertised pages can return HTTP 404. Never claim a
  complete search from one partial page or a failed request.
- Quote the display price or full range in AUD. Keep crossed-out prices
  and manufacturer RRPs separate. Quote `saving_label` only when displayed
  by the store. Never calculate a saving. Inclusion does not establish a discount
  or a price for any one shade. Stock and checkout prices are unknown.
- Show product and listing links and the UTC retrieval time. No price
  date is supplied. Some linked detail pages block automated access.

[Adore Beauty terms](https://www.adorebeauty.com.au/cms/terms-conditions.html)
require written consent for commercial copying, sale or use of site material.
See [promotion conditions](https://www.adorebeauty.com.au/cms/promotional-specific-terms.html)
and [source notes](references/source-notes.md). Use for personal browsing only.

[robots.txt](https://www.adorebeauty.com.au/robots.txt) sets `Crawl-delay: 10`.
Wait at least 10 seconds between requests, including page changes and retries.
