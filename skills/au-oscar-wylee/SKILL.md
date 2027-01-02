---
name: au-oscar-wylee
description: "Find Oscar Wylee Australia glasses and sunglasses by frame name. Look up lens width, bridge and temple length in millimetres and listed AUD price. No prescription, fit advice, stock or checkout quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Oscar Wylee Pty Ltd"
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
  thecolab.source_url: "https://www.oscarwylee.com.au/glasses.html"
  thecolab.allowed_domains: "www.oscarwylee.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Oscar Wylee Australia frames

Use the [Australian storefront](https://www.oscarwylee.com.au/glasses.html) to check a frame model or distinguish related sizes.

```bash
python3 scripts/cli.py find serge
python3 scripts/cli.py frame serge-l-optical --json
python3 scripts/cli.py frame frank-optical
```

- Search with `find` by part of a page handle or sitemap image title, e.g. `"Serge Large"`. Both commands ignore case, accents, quotes and dash styles. Results include optical and sunglasses links. Totals cover recognised candidates in one sitemap. Report any skipped entries. Catalogue coverage is partial.
- Use `frame` with an exact handle. Keep the product name and type with the numeric measurements. The three numbers are lens width, bridge and temple length in millimetres. They do not establish total frame width, personal fit or prescription suitability.
- Quote the displayed single product amount in AUD. Null means price unknown. No stock, lens inclusions, options, multi-pair offers, checkout calculations, health fund claims or bookings.
- `page_modified` and frame `latest_data` are sitemap modification dates with source offsets. Price and measurement update dates are unknown. Retrieval is UTC.

[Oscar Wylee terms and conditions](https://www.oscarwylee.com.au/legal/terms-and-conditions.html) cover sales, lenses and service conditions. Copyright Oscar Wylee Pty Ltd, all rights reserved. No open licence or commercial reuse grant identified. See [source notes](references/source-notes.md).
