---
name: au-little-bird
description: "Look up electronics at Little Bird Electronics Australia. Search for Raspberry Pi, Arduino, sensors and other maker parts, then check AUD prices, SKUs and stock by variant. No delivery estimates or orders."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Little Bird Electronics"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://littlebirdelectronics.com.au/public-api/v1/openapi.json"
  thecolab.allowed_domains: "littlebirdelectronics.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Little Bird Electronics Australia

Use Python 3.10+ and the public catalogue. Search by keywords or part number,
then use the returned handle to check the exact variant.

```bash
python3 skills/au-little-bird/scripts/cli.py search "raspberry pi 5" --page 2 --per-page 2 --json
python3 skills/au-little-bird/scripts/cli.py search RP-SC1642
python3 skills/au-little-bird/scripts/cli.py product raspberry-pi-5 --json
python3 skills/au-little-bird/scripts/cli.py product little-bird-45-in-1-sensor-kit-for-arduino
```

- Search returns one API page (default 10, maximum 100 products). Use the same
  page size as you advance. Check total, total_pages and has_more. Only a
  single page covering the entire query has complete=true. Matches can be broad.
- A product can have stock even if its first SKU is sold out. Use the product
  command for all returned variants and match the SKU before quoting a price
  in AUD including GST. Check in_stock on that variant. A zero price on a
  sold-out variant becomes null in `price_aud`. Its price is unknown.
  available_quantity can include supplier stock. Local availability and lead
  times are unknown.
- Both commands accept `--json`. Each result links to the product. published_at
  preserves the source's UTC offset and dates the listing, as does latest_data
  on detail. The API gives no price or stock update time. retrieved_at is UTC.
- No matches, missing handles and invalid pages exit 2. Blocked requests exit
  4, network failures 5 and unexpected data 6. Preserve retry_after when given.
  No sign-in, cart, ordering or customer data.

The [Open Web Initiative](https://littlebirdelectronics.com.au/open-web)
welcomes API use. The [OpenAPI document](https://littlebirdelectronics.com.au/public-api/v1/openapi.json)
lists MIT and free unauthenticated browsing, limited to 60 requests per minute.
The storefront reserves rights in its content. No broader catalogue reuse
licence is assumed. The CLI makes one catalogue query per invocation.

See [source notes](references/source-notes.md) for stock and price examples.
