---
name: tas-rental-bonds
description: "Look up Tasmania, Australia rental bonds by suburb or postcode and lodgement month. Read weekly rents, bond amounts, bedrooms and dwelling types on the published Active Bonds sheet. Historical records only, no current listings or rent estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Department of Justice (Tasmania)"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.gov.au/data/organization/department-of-justice-tasmania"
  thecolab.allowed_domains: "data.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tasmanian rental bonds

Read a monthly [Department of Justice workbook](https://data.gov.au/data/organization/department-of-justice-tasmania) by bond lodgement month (YYYY-MM) and exact suburb or postcode. Quote multi-word names. Matching ignores case.

```bash
python3 scripts/cli.py 2026-08 "South Hobart" --json
python3 scripts/cli.py 2026-06 7310
```

Return every matching record from the Active Bonds sheet in source order. Retain repeated amounts and the distinction between private and community housing. Weekly rents and one-off bond amounts are Australian dollars. Bedrooms and dwelling descriptions are supplied as recorded, even unusual values. The workbook can include later activations. It does not show which tenancies are still active today. Excludes the Closed Bonds sheet.

Preserve the reported `state`. If it differs from Tasmania, `state_conflict` is true and the actual location is unknown. Report `meta.state_conflicts_in_sheet` for the whole sheet even if the matching rows are unaffected.

Always give the historical month, match count, source and UTC retrieval time. Months use Tasmania's local calendar (Australia/Hobart, including daylight saving). Publication lags. The newest monthly file found at verification was August 2026. No estimate of current rent or vacant homes.

The lookup requires one unambiguous XLSX resource with the modern two-sheet layout. Unsupported or absent months, incomplete catalogue results and changed workbooks exit 6. Blank or unmatched places and invalid inputs exit 2, missing time zone 3, blocks and rate limits 4, network errors 5. Treat errors as unknown.

Data and trimmed fixture © Department of Justice (Tasmania), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Attribute the linked source and identify extracts as reformatted. See [source notes](references/source-notes.md).
