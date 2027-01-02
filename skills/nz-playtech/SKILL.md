---
name: nz-playtech
description: "Search Playtech New Zealand gaming PCs, components and accessories for NZD prices, sale and starting prices, and advertised stock badges. No quantity, store stock or shipping estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Playtech"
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
  thecolab.source_url: "https://playtech.co.nz/search"
  thecolab.allowed_domains: "playtech.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Playtech NZ product search

Run from the skill folder for personal, non-commercial viewing.

```sh
python3 scripts/cli.py vapor
python3 scripts/cli.py vanguard --json
python3 scripts/cli.py mouse --page 3
```

- Use product keywords in [Playtech search](https://playtech.co.nz/search).
  Results may include bundles and whole PCs. Identify the product by its
  full title and link before quoting a price.
- `specifications` lists the label and value pairs printed on that card.
  Configurable PCs may have other options. An empty list means no details
  were read from the card.
- Read one page per call, 12 products at most. Report the page and total.
  Follow `next_page` until null for more. `paging_complete` is true only
  when this response contains every result. Rankings may change between calls.
  If `partial`, give `skipped_count` and the affected products in `skipped`.
- Prices are NZD decimal strings, GST included unless otherwise stated.
  Say “from” when `from_price` is true. `regular_nzd` is the displayed
  comparison price on a sale card. These are listing prices. Exact
  configurations and checkout totals may differ.
- Preserve badges and preorder wording. Null availability means unknown.
  Never infer stock or delivery dates from price, an add button or
  the absence of a sold-out label.
- Cite the source URL and retrieval time in UTC. Listings have no update
  date. An invalid page or bad input exits 2, access blocks 4,
  network errors 5 and unexpected markup 6.

## Terms

[Playtech terms](https://playtech.co.nz/policies/terms-of-service)
sections 2 and 11 cover pricing and copyright. Personal non-commercial
page viewing is permitted. Reproduction, distribution, modification and
republication require express written permission. MIT covers the code.
See [source notes](references/source-notes.md) for parsing details.

Robots.txt excludes collection URLs with sort_by, plus signs or multiple filters, which this lookup does not use.

A confirmed empty search succeeds (exit 0) with an empty results list. Availability remains unknown.
