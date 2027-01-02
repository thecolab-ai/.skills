---
name: au-occupation-income
description: "Australian average and median salary or wages, taxable income and total income for an occupation code or job title, nationally and by sex. Fixed ATO 2023–24 return statistics. No current pay, individual salaries or state breakdown."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Australian Taxation Office"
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
  thecolab.source_url: "https://data.gov.au/data/dataset/faea4485-f407-457d-97f8-3f0822ccd654/resource/3286e287-ee87-4be4-87b2-56c5c6602009/download/ts24individual15occupationsex.xlsx"
  thecolab.allowed_domains: "data.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian income by occupation

Use the [ATO 2023–24 Individuals Table 15A](https://data.gov.au/data/dataset/taxation-statistics-2023-24/resource/3286e287-ee87-4be4-87b2-56c5c6602009)
for a national occupation lookup. Run with Python 3.10+ from the repository root.

```bash
python3 skills/au-occupation-income/scripts/cli.py 'software engineer'
python3 skills/au-occupation-income/scripts/cli.py 254111 --json
python3 skills/au-occupation-income/scripts/cli.py carpenter --sex female --limit 1 --offset 1
```

Search by a six-digit code or a case-insensitive substring of the published
occupation name. Codes can cover several jobs. Table 15A does not list every
alias. Omit `--sex` for the published Total or request `male` or `female`.
The ATO includes unknown or indeterminate sex in Male. Keep omitted rows
unknown. Do not reconstruct counts or treat an absent result as zero.

**Fixed 2023–24 income year.** These national figures cover individual
returns processed by 31 October 2025 and may be incomplete. Give the
occupation code, name, sex category, individual count, income year,
source and UTC retrieval time. Never present these as current offers,
full-time pay or information about a particular person.

- Keep median and average amounts separate, in AUD for the year.
  Salary or wage income includes only nonzero reports. Taxable income
  and total income include reported zeros. The row count does not
  establish how many individuals reported each measure.
- Report `returned` out of `total` for the selected sex and any
  `matches_without_sex_row`. Default limit 10, maximum 50. Use
  `next_offset` with the same filters until null. Paging is local to
  one full download. See [source notes](references/source-notes.md).

Credit the Australian Taxation Office, Taxation statistics 2023–24, under
[CC BY 2.5 Australia](https://creativecommons.org/licenses/by/2.5/au/).
Link the resource and licence and identify changes. Results select rows,
normalise whitespace and show amounts to cents.
