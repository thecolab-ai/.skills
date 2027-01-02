---
name: au-victa-mowers
description: "Look up Victa Australia push and self-propelled mower prices, model numbers and published specifications such as engine and cutting width. No ride-ons, stock check or buying advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Victa Australia"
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
  thecolab.source_url: "https://www.victa.com.au/products/lawn-mowers"
  thecolab.allowed_domains: "www.victa.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victa Australia push mowers

Read one [Victa mower catalogue page](https://www.victa.com.au/products/lawn-mowers).
Copy a returned slug into the mower command for the model number,
product price including GST and technical specifications.

```bash
python3 skills/au-victa-mowers/scripts/cli.py
python3 skills/au-victa-mowers/scripts/cli.py --page 2 --json
python3 skills/au-victa-mowers/scripts/cli.py --mower victa-18-vantage-steel-base-push-mower-1120044 --json
```

- Listings cover the Push Mowers category including its self-propelled,
  hand and utility models. Excludes favourites, ride-ons and other categories.
  Use next_page until paging_complete. The sort order may change.
- Prices are AUD. Keep technical labels, values and units together.
  A missing specification is unknown. This lookup reads the specification
  tables only. Features, warranty conditions, dealer prices, stock,
  purchase and delivery options are outside scope.
- JSON meta gives total listings or technical rows before skips, returned
  count, UTC retrieval time, source URL and null listing date. For a mower,
  cite the product URL, model, title and price under meta.product.
  Report partial results with skipped catalogue positions or section and
  row numbers, all one-based.
- Exit 2 covers invalid inputs and missing models or pages, 4 blocked
  or limited access, 5 network failure and 6 unverifiable responses.

© Roy Gripske and Sons Pty Ltd. The [site](https://www.victa.com.au/)
states that specifications may change without notice. No open licence,
commercial reuse grant or separate website terms found in the navigation
or page sitemap. See [source notes](references/source-notes.md).
