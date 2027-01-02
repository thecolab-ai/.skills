---
name: act-contaminated-sites
description: "Search the Australian Capital Territory (ACT) contaminated sites register by suburb, district or site ID. Shows notified and current block and section fields in the published snapshot. Excludes land search reports and contamination or safety assessments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "environment-and-weather"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.data.act.gov.au/Environment/Register-of-contaminated-sites/ecgf-jdca"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT contaminated sites register

Look up the [ACT Government open-data snapshot](https://www.data.act.gov.au/Environment/Register-of-contaminated-sites/ecgf-jdca). Report the snapshot timestamp and coverage warning alongside any results. [Access Canberra](https://www.accesscanberra.act.gov.au/city-services/contaminated-sites) explains that only sites subject to specified audits are included. A listing may reflect potential contamination. Neither a match nor an absence establishes contamination, safety, remediation or land use.

```bash
python3 skills/act-contaminated-sites/scripts/cli.py --place Strathnairn --json
python3 skills/act-contaminated-sites/scripts/cli.py --id 6539
```

- Supply one exact district or division name (case insensitive) or a register ID. Place search checks both notified and current names. JSON lists the matching fields. A district can share a name with a division.
- Quote both locations as published. District and division labels can be inconsistent. Block, section and ID are identifiers, with no units. Keep literal zeros, dashes and grouped blocks. Missing values appear as null or question marks. Some rows lack a site ID.
- Report matching and register row counts, source URL, snapshot and retrieval times in UTC. The snapshot can lag the [separate Access Canberra register](https://services.accesscanberra.act.gov.au/s/public-registers/generic-register?registerid=register-of-contaminated-sites). “Current” is the column label in that snapshot.
- Exit 2 means invalid input or no match in a populated register. Access and network failures exit 4 or 5. Changed or incomplete data exits 6, and so does a register with no rows. The portal has served one under the same date as the full register. See [source notes](references/source-notes.md).

© ACT Government, [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/), per [dataset metadata](https://www.data.act.gov.au/api/views/ecgf-jdca.json). Rows are filtered and reformatted. The fixture contains a selection of public development area records.

The ACT data portal’s robots.txt asks for one second between requests.
