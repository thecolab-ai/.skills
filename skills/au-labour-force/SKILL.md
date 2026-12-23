---
name: au-labour-force
description: "Australian ABS labour force by state and territory. Look up latest monthly employment, unemployment, underemployment, participation, employment-to-population ratios and changes on a trend or seasonally adjusted basis. NT and ACT trend only. No local or industry estimates."
license: MIT
metadata:
  thecolab.category: "statistics"
  thecolab.source_owner: "Australian Bureau of Statistics"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.abs.gov.au/statistics/labour/employment-and-unemployment/labour-force-australia/latest-release"
  thecolab.allowed_domains: "www.abs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ABS monthly labour force

Read the state and territory tables from [Labour Force, Australia](https://www.abs.gov.au/statistics/labour/employment-and-unemployment/labour-force-australia/latest-release)
with Python 3.10+ from the library root. No authentication or paging.

```bash
python3 skills/au-labour-force/scripts/cli.py adjusted --state TAS
python3 skills/au-labour-force/scripts/cli.py trend --state ACT --json
python3 skills/au-labour-force/scripts/cli.py trend --json
```

- Choose `trend` or `adjusted` (seasonally adjusted). The six states
  NSW, VIC, QLD, SA, WA and TAS and national AU have both. NT and ACT
  have trend only. Omit `--state` to see the whole selected table.
  `returned` counts displayed rows and `total` includes the national row.
- Quote the basis, reference month (`meta.latest_data`), release date and
  source. Employment is people and its monthly change is a percentage.
  The four rates or ratios are percentages and their monthly changes are
  **percentage points** (pts). Keep the source rounding and signs.
  Figures can be revised. Do not mix bases or sum the rows.
- Dates are calendar dates. Flag possibly stale data when `release_due` is
  true in Australia/Sydney. Retrieval is UTC.
  See [source notes](references/source-notes.md).

[ABS copyright and Creative Commons](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
covers these data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the Australian Bureau of Statistics, link source and licence and
identify changes. Exceptions include third-party content, microdata, trademarks,
logos and the Coat of Arms. Output transposes the selected table.
