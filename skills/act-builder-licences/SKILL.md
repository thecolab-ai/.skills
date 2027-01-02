---
name: act-builder-licences
description: "Look up an ACT builder licence number in the Australian Capital Territory construction professionals register. Returns published classes, conditions, endorsements, status and expiry dates. No identity check, disciplinary search or verdict on authority to work."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "housing-and-property"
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
  thecolab.source_url: "https://www.data.act.gov.au/d/de4w-gbt3"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT builder licence entries

From this skill folder, supply the numeric COLA licence number.
The [ACT Government List of Professionals](https://www.data.act.gov.au/d/de4w-gbt3)
receives that number and the occupation filter `Builder`.
These examples use corporate licences.

```bash
python3 scripts/cli.py 200697 --json
python3 scripts/cli.py 1972639 --json
```

- Report every class separately, including expired and repeated entries.
  Quote the published status, class description, condition, endorsement
  and expiry together. An omitted or blank expiry date, class condition
  or endorsement is returned as null, meaning unknown.
- The register is updated daily. Include the UTC register update
  (`latest_data`), UTC retrieval time and source link. Expiries are
  Canberra calendar dates (AEST or AEDT).
- This lookup omits identity, contact, partner and nominee fields. It
  excludes other occupations and the separate disciplinary register.
  Never infer authority to work, identity or a clean disciplinary record.
  A missing number leaves status unknown.
- Output is JSON. Totals count matching rows. The skill warns on snapshots over seven days old and rejects incomplete responses.

Credit ACT Government, List of Professionals,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Rows are filtered and dates reformatted. See [source notes](references/source-notes.md).

The ACT data portal’s robots.txt asks for one second between requests.
