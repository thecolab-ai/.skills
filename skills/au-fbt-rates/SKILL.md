---
name: au-fbt-rates
description: "Australian fringe benefits tax (FBT) rates, Type 1 and 2 gross-up factors, reporting, record keeping and car parking thresholds and benchmark interest by FBT year ending 31 March. No salary packaging calculations or eligibility advice."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Taxation Office"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.ato.gov.au/tax-rates-and-codes/fringe-benefits-tax-rates-and-thresholds"
  thecolab.allowed_domains: "www.ato.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian fringe benefits tax rates

Supply the year **ending 31 March**, so 2027 means 1 April 2026 through
31 March 2027. Do not substitute the income year ending in June.

```bash
python3 scripts/cli.py 2027 --json
python3 scripts/cli.py 2026
python3 scripts/cli.py 2023 --json
```

- Report the FBT percentage and keep the gross-up factors as multipliers.
  Type 1 is for a provider entitled to the relevant GST credit and Type 2
  for a provider without that entitlement. The ATO uses the lower factor
  for reporting regardless of type. Keep the **exceeds** comparison on the
  taxable value separate from the minimum grossed-up amount.
- Amounts are AUD. JSON amounts, factors and percentages are decimal strings.
  These selected rates and thresholds omit employer caps, exemptions,
  charging rates, benefit valuation rules and eligibility tests.
- Include the year end, ATO link, page update (`latest_data`), UTC retrieval
  time and any warning. An unlisted year is unknown. The source can include
  future years. See [source notes](references/source-notes.md).

© Australian Taxation Office for the Commonwealth of Australia. The
[ATO copyright notice](https://www.ato.gov.au/about-ato/using-our-website/copyright-notice)
permits copying, adaptation, modification, transmission and distribution
without suggesting ATO or Commonwealth endorsement. Results filter by year
and normalise whitespace.
