---
name: au-margin-lending
description: "Look up Australian quarterly margin loan balances, credit limits, underlying security values, client accounts and margin call measures from RBA D10. National figures only. Excludes individual loans, interest rates and advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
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
  thecolab.source_url: "https://www.rba.gov.au/statistics/tables/csv/d10-data.csv"
  thecolab.allowed_domains: "www.rba.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian margin lending

Run from this directory with Python 3.10+ and Australia/Sydney time zone data.
Each call reads the full [RBA D10 CSV](https://www.rba.gov.au/statistics/tables/csv/d10-data.csv).

```bash
python3 scripts/cli.py
python3 scripts/cli.py --quarter 2019-Q2 --json
python3 scripts/cli.py --quarter 2019-Q3
```

Omit `--quarter YYYY-Qn` for the latest quarter. All commands support
`--json`. Give the attribution, URL, UTC retrieval time, publication date,
selected quarter end, measure, value and unit. `meta.latest_data` is the
file's latest quarter end, even for historical queries. Report returned
and expected series. When `partial` is true, count and name the skipped
quarters and series as unknown, including gaps outside the selected quarter.

- Lending, aggregate credit limits and security values are in AUD millions.
  Client accounts are in thousands. An account count can include zero
  balances and, from September 2019, net deposits.
- Through June 2019 the RBA survey gives average calls per working day per
  1,000 clients. From September 2019 APRA returns count loans subject to
  calls over the quarter. Multiple calls on a loan do not imply multiple
  loans. Never join these measures or infer a total call count.
- Coverage varies. Protected financing was a subset of total lending
  and ends in June 2020. Check [series breaks](https://www.rba.gov.au/statistics/tables/csv/d10-series-breaks.csv)
  before comparing quarters. See [source notes](references/source-notes.md).

Filtered and reformatted fixture data from RBA 2026 and APRA.
[APRA](https://www.apra.gov.au/copyright) requests credit as
© Australian Prudential Regulation Authority 2024. Its [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
terms cover its website material except logos, the Commonwealth Coat of Arms
and third-party content. Credit the source and identify changes.

[RBA Financial Data terms, section 5](https://www.rba.gov.au/copyright/)
allow personal and commercial use with attribution. Never imply RBA
endorsement. The RBA does not administer these figures as a benchmark.
Users bear the risk of use. Unlawful use and improper commercial exploitation
are prohibited, including deception and misattribution. If charging for
access, tell customers the RBA publishes the data free. Third-party material
requires permission or an applicable licence.

RBA robots.txt excludes search and some asset paths but allows the sources used here.
