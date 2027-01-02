---
name: wa-schools
description: "Find government and non-government schools in Western Australia by name, suburb, postcode or school code. Get the listed address, phone, school classification, year range and semester census student total. Excludes catchments, enrolment eligibility and rankings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.category: "education"
  thecolab.source_owner: "Western Australian Department of Education"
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
  thecolab.source_url: "https://catalogue.data.wa.gov.au/dataset/western-australian-schools-lists"
  thecolab.allowed_domains: "apps.det.wa.edu.au,catalogue.data.wa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WA schools directory

Search the [Education Department list](https://apps.det.wa.edu.au/publicreports/SchoolsListExcel0880.xlsx)
from the repository root with one filter.

```bash
python3 skills/wa-schools/scripts/cli.py --suburb Broome --json
python3 skills/wa-schools/scripts/cli.py --postcode 6725 --json
python3 skills/wa-schools/scripts/cli.py --code 1227
python3 skills/wa-schools/scripts/cli.py --name "Broome Senior High" --json
```

- Name matches a substring of at least three characters. Suburb matches the
  full entry. Both ignore case. Postcode and suburb refer to the physical
  address. All matches are returned. School names can repeat, so keep the
  four-digit code with each result.
- Report `meta.latest_data` (the WA list date) and `meta.census_period`
  separately. `total_students` is the published semester census count of
  primary, full-time secondary and ungraded students. It does not show
  current enrolments or available places. The list excludes facilities
  without direct enrolments and schools closed since the census.
- Preserve the classification and year codes. KIN denotes kindergarten,
  PPR pre-primary and Y01 to Y12 the numbered years. A null phone means
  the directory marks it unknown. The list does not define catchments.
- The date check uses AWST (UTC+8 year round). Retrieval is UTC. Invalid
  input or no match exits 2, access blocks 4, network failures 5 and a
  changed, incomplete or stale workbook 6.

[Western Australian Schools Lists](https://catalogue.data.wa.gov.au/dataset/western-australian-schools-lists)
by the Western Australian Department of Education is published under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI selects
and renames fields. The fixture contains a trimmed selection of school rows.

See [source notes](references/source-notes.md) for workbook checks.
`scripts/test_contract.py` runs offline and `scripts/smoke_test.py` also
downloads the current list.
