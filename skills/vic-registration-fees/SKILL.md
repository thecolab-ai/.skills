---
name: vic-registration-fees
description: "Look up Victoria, Australia annual rego renewal fees for cars and SUVs, utes and vans up to two tonnes, or light trailers and caravans. Lists published risk zones and TAC inclusion. No personalised quote, zone assignment or new registration costs."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "VicRoads"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.vicroads.vic.gov.au/registrations/fees-and-charges/vehicle-fees"
  thecolab.allowed_domains: "www.vicroads.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# VicRoads annual registration renewal fees

Read a vehicle group from the skill folder.

```bash
python3 scripts/cli.py passenger
python3 scripts/cli.py goods --json
python3 scripts/cli.py trailer --json
```

- Quote all published annual AUD amounts for the selected group. Passenger
  vehicles include sedans, station wagons, hatches and SUVs. Goods covers
  utes including dual cab, trays and vans up to two tonnes.
- Both groups include the Transport Accident Commission (TAC) charge.
  The risk zone depends on where the vehicle is usually kept. No zone
  assignment or postcode lookup. Light trailers and caravans have one
  12-month amount and no TAC charge.
- These are renewal guides. Concessions can apply. Excludes short-term
  charges, new registration costs, motorcycles and heavy vehicles.
  Do not calculate a bill. Quote the source, fee block edit time and
  retrieval time in UTC. The effective date is unknown.
- JSON has `meta` and `results` with decimal amounts as strings.
  A null zone means no split is published. See `references/source-notes.md`.

© VicRoads. The [terms of use](https://www.vicroads.vic.gov.au/website-terms/copyright-and-disclaimer)
permit personal or non-commercial use only. Acknowledge VicRoads as copyright
owner. Do not charge a third party, make the material available for commercial
value or use it in a way that adversely affects VicRoads.
