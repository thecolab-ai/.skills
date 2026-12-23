---
name: au-asic-bans
description: "Australian ASIC banned and disqualified register records by ACN, organisation name, exact published person name or document number. Returns historical entries, type, dates and comments. Cannot confirm a person's identity or current legal status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "public-data"
  thecolab.source_owner: "Australian Securities and Investments Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://data.gov.au/data/api/3/action/package_show?id=asic-banned-disqualified-org"
  thecolab.allowed_domains: "data.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ASIC banned and disqualified register entries

Search one weekly Australian Securities and Investments Commission extract for all exact matches. The [organisation file](https://data.gov.au/data/dataset/asic-banned-disqualified-org) and [persons file](https://data.gov.au/data/dataset/asic-banned-disqualified-per) include historical entries.

```bash
python3 skills/au-asic-bans/scripts/cli.py --acn '081 402 379'
python3 skills/au-asic-bans/scripts/cli.py --organisation 'M.A.I Pacific Pty Ltd' --json
```

For the persons file supply `--person` with the exact published spelling including comma, or `--document` with nine digits (optional leading #). Keep leading zeros. Name matching ignores case and repeated spaces. Searches run locally against the downloaded file. The CLI omits address fields.

**A matching name cannot establish identity.** ASIC warns that similar or identical names can refer to different people. Keep all records separate even when document numbers repeat. Neither a match nor a miss establishes current legal status. Never describe a person as currently banned based on these results.

Quote the register, record type, dates, comments, any date warning and the source URL together. Calendar dates appear as YYYY-MM-DD. `end_as_listed` can also be the literal “Permanent banning” or null for unknown. If dates conflict, report the discrepancy without inferring a period. Include the extract timestamp (zone unspecified) and UTC retrieval time.

No pagination. Totals count matching rows. Missing matches and invalid inputs exit 2, access and network failures 4 or 5, stale or invalid files 6. See [source notes](references/source-notes.md).

Credit ASIC under [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/). Fields are selected and dates reformatted.
