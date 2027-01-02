---
name: nz-muffin-break
description: "Find Muffin Break cafés in New Zealand by name, suburb, shopping centre or town in the public store locator. Returns map pins, listed addresses, phones and branch page dates. No trading hours or confirmation of current operation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Muffin Break New Zealand"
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
  thecolab.source_url: "https://muffinbreak.co.nz/wp-json/store-locator/v1/store/"
  thecolab.allowed_domains: "muffinbreak.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Muffin Break NZ store finder

Search part of a name or address, or combine whole words across the
locator fields in any order. Case, macrons, quotes and dash styles are
optional. A town search finds only entries that mention the town.
The map can list a suburb alone or a street named after another town.

~~~sh
python3 scripts/cli.py "Te Rapa" --json
python3 scripts/cli.py "Albany Auckland" --details
python3 scripts/cli.py Christchurch --json
~~~

Give the matching stores, both locator address lines, phone if listed,
branch links and approximate map coordinates (latitude, longitude in
decimal degrees). A null phone is unknown. Some locator addresses lack
street numbers or repeat text. Branch pages can word the address differently.

For one matching location, `--details` reads its branch page. Report
`page_address` and `page_phone` separately if they differ from the map.
An ambiguous search with this flag exits 2. Search uses only the map fields.

Include the [locator feed](https://muffinbreak.co.nz/wp-json/store-locator/v1/store/),
UTC retrieval time and each branch page's [sitemap](https://muffinbreak.co.nz/stores-sitemap.xml)
modification date. These dates can be years old. The map has no effective
date and cannot confirm the store is operating. Check directly before travel.

[Muffin Break NZ](https://muffinbreak.co.nz/) displays a copyright notice.
Its [privacy policy](https://muffinbreak.co.nz/privacy-policy/) covers
personal information. No open licence or commercial reuse grant found for
the store listings. Check permission for redistribution or commercial use.
See [source notes](references/source-notes.md).

Report `meta.skipped_count` and `meta.skipped` for any omitted stores.
A miss with skips, an empty directory or a sitemap without branch pages
exits 6. A miss on a complete directory exits 2.
