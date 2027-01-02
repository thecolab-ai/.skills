---
name: nz-2-cheap-cars
description: "Search advertised used cars at 2 Cheap Cars dealerships in New Zealand by make, model, location or maximum advertised price. See NZD prices, on-road cost wording, mileage, specifications and listing links. No stock confirmation, finance or drive-away totals."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "2 Cheap Cars"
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
  thecolab.source_url: "https://www.2cheapcars.co.nz/home/all"
  thecolab.allowed_domains: "www.2cheapcars.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# 2 Cheap Cars NZ advertisements

Run from the skill folder with Python 3.10+ and the repository library.

```bash
python3 scripts/cli.py --make Toyota --model Aqua --location Manukau --max-price 10500
python3 scripts/cli.py --make Nissan --location Wairau --json
```

Search [All Cars](https://www.2cheapcars.co.nz/home/all). Supply at least
one filter. Make and model match exactly, location by substring, all
case insensitive. Use the model alone without year or trim. A location
can match multiple dealerships. The optional maximum is inclusive,
in whole NZD, and applies to the advertised price before additions.
All matching ads return in page order with a link to each vehicle.

Report the advertised price, on-road cost marker, dealership, odometer
(km), specifications, source link and UTC retrieval together. Local time
is Pacific/Auckland. The inventory is undated. The year describes the car.
The +ORC* marker means extra on-road costs. A null marker means the card
omits it. Individual ads can still exclude those costs. Never assume a
drive-away price or confirmed availability. No finance, quotes or purchases.

A count mismatch, changed prices within a card or unexpected paging fails
the entire lookup. Unknown values and combinations with no matches exit 2.
An empty search cannot establish that a vehicle is out of stock.

The dealer’s [privacy policy](https://www.2cheapcars.co.nz/other/privacy-policy)
covers personal information. No open licence for listings was identified.
Check permission before reuse. This reads the public inventory only.
See [source notes](references/source-notes.md).
