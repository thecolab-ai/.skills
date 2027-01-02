---
name: nz-east-coast-airport-parking
description: "Look up New Zealand East Coast airport parking rates in Napier (Hawke’s Bay Airport) and Gisborne. Returns free periods, hourly and daily charges, stay limits and published fee notes. No parking calculator, live spaces or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "hawkes-bay,gisborne"
  thecolab.category: "transport"
  thecolab.source_owner: "Hawke’s Bay Airport and Gisborne Airport"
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
  thecolab.source_url: "https://hawkesbay-airport.co.nz/parking-your-car/"
  thecolab.allowed_domains: "hawkesbay-airport.co.nz,gisborneairport.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Napier and Gisborne airport parking

From this directory, read one airport's published NZD rate table.

```bash
python3 scripts/cli.py napier
python3 scripts/cli.py gisborne --json
```

- [Hawke’s Bay Airport, Napier](https://hawkesbay-airport.co.nz/parking-your-car/) shows P120 and Main side by side. Keep the two-hour P120 limit even when reporting a daily maximum. N/A means inapplicable. Include the card surcharge and payment conditions. The airport says the pay station amount takes precedence.
- [Gisborne Airport](https://gisborneairport.nz/parking-and-transport/car-parking) lists GST-inclusive charges, an additional-day rate, a lost-ticket charge and a maximum stay. Keep qualifications in `meta.conditions`.
- Report bands as printed. Overlapping boundaries and exact charges are unresolved. Do not calculate costs, infer rates from calculators, check availability or book.
- Both commands accept `--json`. Total counts individual park and duration pairs on one unpaged page. Time zone is Pacific/Auckland. Napier's `latest_data` is the page modification timestamp. Gisborne's page date and both fee effective dates are unknown. Current rates are unconfirmed.
- Invalid input exits 2, blocked or rate limited 4, unavailable 5 and changed or incomplete data 6.

Both linked pages carry airport copyright. Gisborne reserves all rights. No open licence was found for either. Napier links its [parking terms](https://hawkesbay-airport.co.nz/wp-content/uploads/2024/05/Carpark-Terms-and-Conditions2.pdf). See [source notes](references/source-notes.md).

The airports’ robots.txt files request at least three seconds between Napier requests and ten seconds between Gisborne requests.
