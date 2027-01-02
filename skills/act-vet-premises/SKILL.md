---
name: act-vet-premises
description: "Look up Australian Capital Territory (ACT) registered veterinary premises by suburb, practice name or registration number. Returns clinic and hospital addresses, categories, conditions and published expiry dates. Excludes individual vets, opening hours and availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "health"
  thecolab.source_owner: "ACT Veterinary Practitioners Board"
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
  thecolab.source_url: "https://www.data.act.gov.au/Plants-and-Animals/Register-of-ACT-Veterinary-Premises/5g9m-zdfa"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT veterinary premises

Search the [ACT Veterinary Practitioners Board premises register](https://www.data.act.gov.au/Plants-and-Animals/Register-of-ACT-Veterinary-Premises/5g9m-zdfa) for listed clinics, consulting rooms, hospitals and mobile practices. This snapshot covers premises. It cannot confirm present standing, an individual vet's registration, service availability or operating hours.

```bash
python3 skills/act-vet-premises/scripts/cli.py --suburb Belconnen
python3 skills/act-vet-premises/scripts/cli.py --number VP058 --json
python3 skills/act-vet-premises/scripts/cli.py --name "Wildlife Centre" --json
```

- Supply one full suburb, full premises number or part of the business name. Matching ignores case. A listed suburb can be outside Canberra and does not define a mobile service area.
- Report all matching premises, including repeated registration numbers. `rows_with_number` counts them across the entire register. Preserve categories, conditions and radiation licence wording. Missing address or licence fields mean unknown.
- Include the published expiry as a Canberra calendar date (Australia/Sydney), register update and retrieval times in UTC, source link and row counts. Use the [Board directory](https://www.cityservices.act.gov.au/pets-and-wildlife/veterinary-practitioners-board/vets-in-the-act) for context.
- Invalid input, or an unmatched search of a populated register, exits 2. An empty register exits 6, because the portal has answered that way for a populated register. Blocked requests and network failures exit 4 or 5. Incomplete or changed data exits 6. See [source notes](references/source-notes.md).

© ACT Government (TCCS), [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/) per [dataset metadata](https://www.data.act.gov.au/api/views/5g9m-zdfa.json). Rows are filtered and reformatted. Registration holder names are omitted.

The ACT data portal’s robots.txt asks for one second between requests.
