---
name: act-vehicle-inspections
description: "Find authorised roadworthy inspection stations in the ACT, Australia and nearby NSW listed by Access Canberra. Search by business, address, district or published map point. No vehicle eligibility checks, fees, hours, appointments or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw,act"
  thecolab.category: "transport"
  thecolab.source_owner: "Access Canberra"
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
  thecolab.source_url: "https://www.data.act.gov.au/resource/urej-vanz.json"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT authorised vehicle inspection stations

Run from the skill folder. Each lookup reads metadata and the
[Access Canberra station directory](https://www.data.act.gov.au/d/urej-vanz)
one second apart. Allow at least one second between commands.

```bash
python3 scripts/cli.py --district "Weston Creek"
python3 scripts/cli.py --match Fyshwick --json
python3 scripts/cli.py --bbox=149.1,-35.35,149.2,-35.3 --format geojson
```

Use at least one filter. They combine locally. `--district` matches a
whole district, while `--match` searches part of the name or street
address. Both ignore case. Phone numbers are business contacts as
published. Blank numbers are unknown. Do not supply a missing prefix.

**Map points can disagree with the address.** Report the listed address
and caveat. Use the address filter for suburb searches. A `--bbox`
matches published points inside or touching west,south,east,north in
WGS84 decimal degrees, so nearby businesses may be missed. GeoJSON
uses longitude then latitude.

Give the [directory](https://www.data.act.gov.au/d/urej-vanz), directory
update (`meta.latest_data`), retrieval time and business details.
Timestamps are UTC. This monthly directory includes stations outside
the ACT. It cannot establish availability, hours, fees or whether a
particular vehicle can be inspected there. See [Access Canberra's inspection information](https://www.accesscanberra.act.gov.au/driving-transport-and-parking/registration/roadworthy-inspections).

Credit Access Canberra, © Australian Capital Territory,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Data selected,
filtered and reformatted. See [source notes](references/source-notes.md).
