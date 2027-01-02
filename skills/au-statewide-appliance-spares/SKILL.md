---
name: au-statewide-appliance-spares
description: "Check a Statewide Appliance Spares Australia product URL for the part number, replaced part numbers, single-item price and availability label. Distinguishes AUD from NZD on New Zealand connections. No fit advice or delivery quotes."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Statewide Appliance Spares"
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
  thecolab.source_url: "https://www.statewideapp.com.au/"
  thecolab.allowed_domains: "www.statewideapp.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Statewide Appliance Spares

Use a [Statewide](https://www.statewideapp.com.au/) product page or its
hyphenated slug, without tracking parameters. Run from this skill folder
with Python 3.10+ and Sydney time zone data. Some cloud
servers get HTTP 403. Try a home connection if blocked.

```bash
python3 scripts/cli.py https://www.statewideapp.com.au/filter-water-73975 --json
python3 scripts/cli.py asko-condenser-dryer-foam-filter-t408hdw-810183
python3 scripts/cli.py miele-dishwasher-micro-filter-plate-stainless-steel-g1142-scu-9632790
```

Give the full heading, part number, replaced numbers as printed, single
item or pack price, currency, validity date, stock label, page URL and
retrieval time in UTC. An NZ connection can show NZD for the same URL
that shows AUD in Australia. Use only the returned currency. For an AUD
quote use an Australian connection. Category “From” prices may require a
multi-buy. This lookup omits discounts for extra quantities and freight.

A replacement listing does not confirm appliance fit. No search,
model matching, branch quantities, dispatch guarantee or purchase.
Null fields are unknown. Report any partial result and its unknown fields.
The product page has no verified revision date. One link gives one item,
with no paging. See [source notes](references/source-notes.md).

[Conditions of use](https://www.statewideapp.com.au/conditions-of-use)
reserve copyright in website material. Use, copying, modification,
transmission, storage, publication or distribution require permission
except as allowed by copyright legislation. No open licence identified.
