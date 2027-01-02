---
name: melbourne-queen-victoria-market
description: "Find trader profiles and stall locations at Queen Victoria Market in Melbourne, Australia. Search by trader URL words or look up a trader ID for the posted shed, shop or stall, including weekday variations. Excludes real-time trading hours, attendance, products and stock."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Queen Victoria Market Pty Ltd"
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
  thecolab.source_url: "https://qvm.com.au/meet-our-traders/"
  thecolab.allowed_domains: "qvm.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queen Victoria Market traders and stall locations

Use the market's [trader directory](https://qvm.com.au/meet-our-traders/)
to locate a business in Melbourne. Search the public profile URLs, then
use a returned ID to check that trader's own location field.

```bash
python3 scripts/cli.py search 'Market Lane Coffee' --json
python3 scripts/cli.py search 'Market Lane Coffee – Victoria Street' --json
python3 scripts/cli.py stall the-borek-shop
python3 scripts/cli.py stall ht-clothing --json
```

- Search matches consecutive URL text ignoring case, punctuation, spaces
  and accents. Use a short distinctive word. URL spellings can differ
  from names. If a longer query has no URL match, search may check up to
  three profile titles for a branch name. This does not cover all names,
  products, categories or profile descriptions.
- The [trader sitemap](https://qvm.com.au/trader-sitemap.xml) supplies
  IDs and page modification dates. All indexed matches are returned.
  `paging_complete` covers the index only. Unlisted traders are unknown.
  Report skipped entries from `meta.skipped` when present. A miss in a
  complete index exits 2. A miss with skipped entries or a root-only,
  split or inconsistent sitemap exits 6.
- Check the returned business name, category and all `location_lines`
  together. Preserve day labels as printed (Australia/Melbourne).
  A missing location is null with `partial` true. Never infer a stall
  from a name, map button or narrative.
- `latest_data` is the latest index modification for search or the selected
  profile's modification for stall. These dates can be years old.
  Retrieval is UTC. Confirm changes with the market. A listing does
  not establish attendance, stock or current trading hours.

© Queen Victoria Market, all rights reserved. The [market policies](https://qvm.com.au/policies/)
do not identify an open reuse licence. Check permission before redistribution.
See [source notes](references/source-notes.md).
