---
name: nz-pie-awards
description: "Look up New Zealand Bakels Supreme Pie Awards results for 2024, 2025 or 2026 by bakery, address, pie description, category or placing. Includes the overall winner and category tables, without current menu or stock information."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Bakels New Zealand"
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
  thecolab.source_url: "https://pieawards.nz/winners/pie-awards/2026"
  thecolab.allowed_domains: "pieawards.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand Bakels Supreme Pie Awards

Run from the skill folder. No authentication required.

```bash
python3 scripts/cli.py --place supreme
python3 scripts/cli.py --year 2025 --category "gourmet meat" --place gold --json
python3 scripts/cli.py --year 2024 --search Sumatra
```

Choose one competition year with `--year` (2024, 2025 or the default 2026).
Use `--search` for part of a bakery name, address or pie description and
`--category` for part of a category name. Both ignore case, apostrophes
and accents and treat & as “and”. Combine filters to narrow the results.
`--place` accepts `supreme`, `gold`, `silver`, `bronze`, `commended` (Highly
Commended) or `5th` through `10th`. No matches returns an error.

Each edition lists 104 placements across 11 categories. Commercial/Wholesale
ends at Highly Commended. The Supreme winner is marked on its gold row.
Only Gourmet Meat, Vegetarian and Café Boutique have individual pie
descriptions. Other descriptions are null. Addresses are historical entries.
The source gives a competition year (`latest_data`), retrieval time is UTC.

The [results page](https://pieawards.nz/winners/pie-awards/2026) states
copyright Bakels New Zealand. No separate reuse licence was linked there.
The [conditions of entry](https://pieawards.nz/competition-info#conditions-of-entry)
require permission to reproduce the award name and logo, which belong to NZ Bakels Ltd.
The [robots file](https://pieawards.nz/robots.txt)
asks for a two-second delay between requests. Each command reads one page.
See [source notes](references/source-notes.md).
