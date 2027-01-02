---
name: nz-sals-pizza
description: "Look up Sal's New Zealand pizza menu prices in NZD for a slice, a 14-inch pizza and an 18-inch pizza. Identifies pizzas pictured without prices. Excludes deals, sides, local availability, delivery and ordering."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Sal's Authentic New York Pizza"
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
  thecolab.source_url: "https://www.sals.co.nz/menu/"
  thecolab.allowed_domains: "www.sals.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Sal's NZ pizza prices

Run from the skill folder. No authentication required.

```bash
python3 scripts/cli.py Pepperoni
python3 scripts/cli.py "Buffalo Chicken" --json
python3 scripts/cli.py Mushroom
```

Search pizza names by case-insensitive substring. Omit the name to list
every pizza in the Large 18" New York Pies gallery. An unmatched name is
an error. Keep distinct matches separate.

Prices in NZD are for a slice, a 14-inch pizza and an 18-inch pizza.
The [NZ menu](https://www.sals.co.nz/menu/) has separate Classic and
Legendary price lists. A pictured pizza without a matching row has
`price_listed: false`, null category and null prices. No inference about
availability, price at a particular branch, delivery or specials is possible.

`total` counts matches. `pictured` and `priced` cover the entire pizza gallery.
`latest_data` is the menu page modification timestamp, which does not
establish when prices apply. Retrieval time is UTC.

No separate website terms or reuse licence were linked from the public menu.
Attribute and link to Sal's. MIT covers the code. See [source notes](references/source-notes.md).
