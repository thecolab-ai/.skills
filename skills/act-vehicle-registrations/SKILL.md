---
name: act-vehicle-registrations
description: "Look up ACT, Australia registered vehicle counts at the start of a month by vehicle type and fuel, including electric, hybrid and plug-in hybrid. Fleet totals only, no individual registration checks or sales."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "transport"
  thecolab.source_owner: "Access Canberra, ACT Government"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.data.act.gov.au/Transport/Total-vehicles-registered-in-the-ACT/x4hp-vihn"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT registered vehicle fleet

Run from the skill folder. Omit filters for the full latest snapshot.
Choose a published month and exact labels, ignoring case.

```bash
python3 scripts/cli.py --fuel Electric
python3 scripts/cli.py --month 2024-05 --type "Light Vehicle" --fuel "Plug-in Hybrid Electric" --json
python3 scripts/cli.py --month 2026-12 --json
```

- Report the first day of the selected month (`meta.snapshot`) in Canberra
  calendar dates, AEST or AEDT. The stock of registered vehicles includes
  trailers. It does not measure new registrations, transfers or sales.
- `meta.matching_vehicles` sums all returned groups for that day. Unfiltered
  results include null fuel for omitted and blank source values. Keep
  “Not Applicable” separate. Missing combinations are unknown. Electric,
  Hybrid, Plug-in Hybrid Electric and Hydrogen Fuel Cell Electric are
  distinct labels. No inferred emissions categories.
- Trailer classification changed in May 2023 when unpowered vehicles were
  reclassified and May 2024 when trailers split into heavy and light.
  Access Canberra reports a correction and reload on 22 July 2025.
- `latest_data` is the newest month in the register even for historical
  queries. Include the dataset update timestamp and UTC retrieval time.
  The CLI verifies one full download against source metadata before
  filtering. See [source notes](references/source-notes.md).

Credit [Access Canberra, ACT Government](https://www.data.act.gov.au/Transport/Total-vehicles-registered-in-the-ACT/x4hp-vihn),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Data is filtered,
normalised and summed.

The ACT data portal’s robots.txt asks for one second between requests.
