---
name: au-health-fund-benefits
description: "Check Australian private health insurance membership by fund and state, or industry benefits paid by state from APRA’s latest annual workbook. No individual fund payouts, policy entitlements, premiums or recommendations."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Australian Prudential Regulation Authority"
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
  thecolab.source_url: "https://www.apra.gov.au/news-and-publications/annual-private-health-insurance-statistics"
  thecolab.allowed_domains: "www.apra.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian private health insurance membership and benefits

Use [APRA annual statistics](https://www.apra.gov.au/news-and-publications/annual-private-health-insurance-statistics) to look up membership or industry payments. Python 3.10+ and Sydney time zone data. No login. Each call reads one annual XLSX file (about 17 MiB) and filters locally.

## Usage

Run from the skill folder.

```sh
python3 scripts/cli.py membership --fund HCF --state ACT
python3 scripts/cli.py benefits --state TAS --json
```

Both commands default to Australia (AU). Other choices are NSW, VIC, QLD, SA, WA, TAS, ACT and NT.

- Membership gives separate counts for policies and people in hospital treatment, general treatment only and the whole fund at 30 June. Match an exact APRA abbreviation or a case-insensitive fragment of the full insurer name. Brand names may differ. Without a fund filter the table includes the Industry aggregate. Never sum that with fund rows. Include workbook transfer notes.
- Benefits gives industry totals for the financial year ending 30 June, in thousands of Australian dollars. Values are decimal strings rounded to three places in that unit. Keep the treatment footnotes. Totals can differ from rounded components. The table does not provide fund-level benefits or individual entitlements.

Metadata includes the period end, publication date, source links, UTC retrieval, matched and returned row counts and completion. Australian calendar dates, checked against Sydney (AEST/AEDT). No pagination. Invalid input or no match exits 2, access block 4, network failure 5, unverifiable data 6.

## Attribution

© Australian Prudential Regulation Authority (APRA) 2024. Workbook General information specifies [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/). This lookup selects and reformats published cells. No APRA endorsement. [Website copyright](https://www.apra.gov.au/copyright) specifies CC BY 4.0 with exceptions for the Commonwealth Coat of Arms, APRA and APRA Connect logos and protected third-party material. See [source notes](references/source-notes.md).

APRA robots.txt excludes /search/ and /search? paths, which this command avoids.
