---
name: au-census-postcodes
description: "Australian 2021 Census QuickStats by four-digit postcode. Look up ABS Postal Area population, median age, families, dwellings, household income, rent and mortgage repayments. Historical summary only, no current prices or address matching."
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
  thecolab.source_url: "https://www.abs.gov.au/census/find-census-data/quickstats/2021/POA2000"
  thecolab.allowed_domains: "www.abs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Census by postcode

Read the three summary tables in [ABS All persons QuickStats](https://www.abs.gov.au/census/find-census-data/quickstats/2021/POA2000).
From the library root with Python 3.10+ supply exactly four digits. Keep leading zeros.

```bash
python3 skills/au-census-postcodes/scripts/cli.py 0800
python3 skills/au-census-postcodes/scripts/cli.py 2611 --json
```

- Quote the ABS area label, source and **2021 Census** year (`meta.latest_data`).
  Postal Areas approximate postcodes and can cross state borders. An address or
  a post office box code may have no corresponding area.
- One public page returns one summary, without paging. People, families and
  private dwellings are counts. Sex shares are percentages. Age is in years.
  Household income and rent are weekly AUD, mortgage repayments monthly AUD.
  Median rent excludes rent-free dwellings. These historical medians do not
  measure current market prices. ABS adjusts counts for confidentiality.
- Retrieval time is UTC. Report errors for missing or suppressed values.
  See [source notes](references/source-notes.md) for checks and limitations.

[ABS copyright and Creative Commons](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
covers these data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the Australian Bureau of Statistics, link source and licence and
identify changes. Exceptions include third-party content, microdata, trademarks,
logos and the Coat of Arms. The output reformats summary fields.
