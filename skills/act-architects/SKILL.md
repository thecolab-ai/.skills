---
name: act-architects
description: "Look up architects listed by Access Canberra in the Australian Capital Territory by name, registration number or business location. Reports the published expiry date. No firm accreditation, work eligibility or contact information."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney time zone data and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "ACT Government"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.data.act.gov.au/d/5gye-c7hr"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT architect registrations

Search [Currently Registered Architects](https://www.data.act.gov.au/d/5gye-c7hr)
from Access Canberra. This daily list includes architects with business
locations outside the Australian Capital Territory.

```bash
python3 scripts/cli.py --location "O'Connor"
python3 scripts/cli.py --location "KINGSTON ACT" --json
python3 scripts/cli.py --name son --json
```

- Choose at least one filter. They combine. Use `--number` for the
  exact registration digits. Names match a fragment of given names
  followed by surname. Business locations match a fragment of the
  printed text. Text ignores case and repeated spaces. Quotes, dashes and accents are normalized.
- Report each name, registration number, business location where supplied
  and expiry date (Canberra local date, Australia/Sydney). Some locations
  have no postcode. A missing location is unknown. A register match or a
  printed date cannot establish eligibility, current status or firm approval.
- Cite source URL, snapshot time and retrieval time in UTC. Give
  returned and total row counts. Report skipped records, any past
  expiries and `missing_locations`, counted after name and number
  filters and before location filtering. A location search that excludes
  unknown locations is partial. See [source notes](references/source-notes.md).

© Australian Capital Territory, Access Canberra.
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Filtered and reformatted, with ISO dates added.

The ACT data portal’s robots.txt asks for one second between requests.
