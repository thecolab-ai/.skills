---
name: au-bond-yields
description: "Australian government bond yields from RBA F2 and F2.1 for academic research. Look up daily closing estimates or monthly averages for 2, 3, 5 and 10 years and indexed 10-year bonds. No bond prices, individual ISIN yields, forecasts or financial benchmarks."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Reserve Bank of Australia"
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
  thecolab.source_url: "https://www.rba.gov.au/statistics/tables/csv/f2-data.csv"
  thecolab.allowed_domains: "www.rba.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian government bond yields

For academic research. The RBA cautions against regulatory or commercial
reliance on these estimates. They may be delayed or revised, can differ
from market prices and have no financial benchmark status.

```bash
python3 skills/au-bond-yields/scripts/cli.py daily
python3 skills/au-bond-yields/scripts/cli.py monthly 2026-11 --json
python3 skills/au-bond-yields/scripts/cli.py daily 2013-05-20 --json
```

- Use `daily [YYYY-MM-DD]` for [F2](https://www.rba.gov.au/statistics/tables/csv/f2-data.csv)
  closing estimates or `monthly [YYYY-MM]` for [F2.1](https://www.rba.gov.au/statistics/tables/csv/f2.1-data.csv)
  averages of daily closes. Omit the period for the last file row. No
  substitution for missing observations. One CSV per call, no pagination.
- Quote the period, basis, maturity and series ID. Values are interpolated
  yields in percent per annum as decimal strings. The nominal and indexed
  10-year yields are different series. Never infer a coupon or a price.
- Keep nulls unknown and report `available` of five, especially when
  `partial` is true. Include the warning, source and attribution.
  `period` is the row selected. `latest_data` is the final file row.
  Give its age in calendar days (Australia/Sydney), publication date
  and UTC retrieval time. Current yields may be unknown.
  See [source notes](references/source-notes.md).

## Reuse and verification

[Copyright and Disclaimer Notice, sections 2–5 and 7](https://www.rba.gov.au/copyright/)
applies to the data separately from the code licence. Attribute as
`Source: RBA [year]`. Personal and commercial use are subject to the RBA's
conditions and disclaimers. Do not imply endorsement, misattribute, use
unlawfully or exploit improperly. If charging for access, tell customers the
RBA publishes the data free. Third-party material requires separate permission.
The RBA does not administer its other financial data as a benchmark.

RBA robots.txt excludes search and some asset paths but allows the sources used here.
