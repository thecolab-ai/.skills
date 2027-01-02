---
name: christchurch-airport-parking
description: "Look up Christchurch Airport (CHC) drive-up parking prices in New Zealand by car park and published length of stay, including extra-day charges. Excludes pre-booking quotes, availability and calculated totals."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "transport"
  thecolab.source_owner: "Christchurch International Airport Limited"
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
  thecolab.source_url: "https://www.christchurchairport.co.nz/travellers/parking-and-transport/parking-options/drive-up-rates/"
  thecolab.allowed_domains: "www.christchurchairport.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch Airport drive-up parking

Run from the skill folder with Python 3.10+ and the repository library.

```bash
python3 scripts/cli.py --park express
python3 scripts/cli.py --park park-and-ride --json
python3 scripts/cli.py --json
```

Omit `--park` for all five tables. Other choices are `short-stay`,
`long-stay` and `orchard-road`. Published names like `"Express Park"` and
`"Park & Ride"` also work. Return the car park, duration and NZD rate
together, preserving the airport’s boundaries. A plus sign marks an
additional charge for each subsequent day **or part day**. Times are local
to Christchurch (Pacific/Auckland). The [airport](https://www.christchurchairport.co.nz/travellers/parking-and-transport/parking-options/drive-up-rates/)
gives no effective date. Include the UTC retrieval time and source link.
Report any skipped bands by park and expected duration. A missing rate is unknown.
Use `meta.payment_notes` for the airport’s fee, Eftpos and receipt conditions when listed.
These are drive-up charges only. No bookings, online offers, space counts,
duration calculations or totals.

© Christchurch International Airport Limited. Under its
[website terms](https://www.christchurchairport.co.nz/terms-and-conditions/)
prior written permission is required for use, reproduction, storage or
distribution of site works and for commercialising information obtained
from the site. Use only as permitted. No licence to the data is included.
See [source notes](references/source-notes.md).
