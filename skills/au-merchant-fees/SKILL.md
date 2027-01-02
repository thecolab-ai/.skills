---
name: au-merchant-fees
description: "Look up Australian average total merchant fees as a percentage of card purchase value by quarter, network and card type. Includes published domestic, international and device splits. No customer surcharges or individual merchant pricing."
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
  thecolab.source_url: "https://www.rba.gov.au/statistics/tables/csv/c3-data.csv"
  thecolab.allowed_domains: "www.rba.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian card merchant fees

Use Python 3.10+ and system time zone data from this directory. One
public download of [RBA C3](https://www.rba.gov.au/statistics/tables/csv/c3-data.csv)
per call. No credentials or cache.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --network visa
python3 scripts/cli.py --quarter 2020-Q2 --network combined
```

Omit `--quarter` for the latest calendar quarter. Omit `--network`
for every published total fee series in that quarter. Options include
`visa`, `mastercard`, `eftpos`, `amex`, `diners` and `combined`.
All commands support JSON.

Give the series ID and full title, quarter end, percentage of purchase
value, publication date, UTC retrieval time, source URL and attribution
including publication year. These original quarterly averages cover
merchant service fees plus other acquiring or facilitating fees. A
value of 0.54 means 0.54%. Aggregates and subsets overlap. Never add
them or infer customer surcharges or individual pricing. Domestic means
Australian-issued cards. Device-not-present covers remote purchases.

Keep all [series breaks](https://www.rba.gov.au/statistics/tables/csv/c3-series-breaks.csv)
in mind. The Mastercard and Visa combined series ends in June 2020
and included Bankcard before June 2007. Separate Visa and Mastercard
series start in September 2020. Coverage changed in December 2022 and
December 2024. Diners Club ends in September 2024. Transaction mix and
pricing arrangements can affect comparisons. See the [C3 workbook notes](https://www.rba.gov.au/statistics/tables/xls/c03hist.xlsx).

Report returned versus expected series for the quarter. If `partial`
is true, disclose `skipped` quarter and series pairs across the file.
Absent observations are unknown. See [source notes](references/source-notes.md).

Source: RBA 2026 for the fixture. [RBA Financial Data terms, section 5](https://www.rba.gov.au/copyright/)
allow personal and commercial use with attribution. Never imply RBA
endorsement. The RBA does not administer these figures as a benchmark.
Users bear the risk of use. Unlawful use and improper commercial exploitation
are prohibited, including deception and misattribution. If charging for
access, tell customers the RBA publishes the data free. Third-party material
requires permission or an applicable licence.

This skill
selects and reformats published data. No endorsement is implied.

RBA robots.txt excludes search and some asset paths but allows the sources used here.
