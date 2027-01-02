---
name: au-mysuper-annual
description: "Australian MySuper annual net returns and fees for APRA’s AUD 50,000 representative member. Search a super fund, product or lifecycle stage in the annual Comprehensive Product Performance Package. No rankings, personal estimates or advice."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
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
  thecolab.source_url: "https://www.apra.gov.au/cppp-product-performance"
  thecolab.allowed_domains: "www.apra.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# MySuper annual net returns and fees

Use Python 3.10+ and Australia/Sydney time zone data from the repository root.
Each lookup fetches [APRA's annual publication](https://www.apra.gov.au/cppp-product-performance)
and the linked MySuper XLSX. Search by a case-insensitive substring of fund,
product or lifecycle stage name. Keep all matches.

```bash
python3 skills/au-mysuper-annual/scripts/cli.py AustralianSuper --json
python3 skills/au-mysuper-annual/scripts/cli.py "CFS Lifestage (2005-2009)"
python3 skills/au-mysuper-annual/scripts/cli.py "IOOF MySuper" --json
```

- Report the fund, product, public offer status, lifecycle stage if present,
  reference date, publication date, workbook link and any row note. Preserve
  APRA's dagger warning about gross-of-tax investment returns. Never rank,
  select a stage for someone or infer membership eligibility.
- `net_return_percent_pa` contains annualised **net returns** over 3, 5, 7
  and 10 years ending on `meta.latest_data` for a representative member with
  AUD 50,000. These differ from the workbook's net investment return columns.
  Preserve null as unavailable. Historical returns can include combined histories.
- Administration and total fees and costs are percentages of a standard
  AUD 50,000 balance, net of tax. Administration includes advice. Total
  includes administration, advice, investment and transaction fees and costs.
  It excludes member activity fees. Do not add these percentages together.
- All percentage values are decimal strings in percent units. These are historical
  observations only. Dates are Australian calendar dates, retrieval is UTC.
  Flag `older_than_400_days` as a potentially stale publication.
- `products` counts products. `returned` and `total` count matching and available
  rows with measures, one per single strategy or lifecycle stage. No paging.
  See [source notes](references/source-notes.md) for parsing, tests and errors.

© Australian Prudential Regulation Authority. APRA's workbook Notes apply
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Attribute APRA,
identify changes and do not imply endorsement. [APRA copyright](https://www.apra.gov.au/copyright)
excludes protected third-party content, logos and the Commonwealth Coat of Arms.
This lookup selects columns and displays proportions as percentages.
