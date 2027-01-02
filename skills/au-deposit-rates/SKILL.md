---
name: au-deposit-rates
description: "Australian average deposit interest rates paid to households, institutions or all depositors. Look up monthly historical or latest RBA F4.1 at-call, outstanding term and new term deposit rates. No advertised offers, individual banks or returns calculator."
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
  thecolab.source_url: "https://www.rba.gov.au/statistics/tables/csv/f4.1-data.csv"
  thecolab.allowed_domains: "www.rba.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian paid deposit rates

Use [RBA statistical table F4.1](https://www.rba.gov.au/statistics/tables/)
with Python 3.10+ and Sydney time zone data from the library root.

```bash
python3 skills/au-deposit-rates/scripts/cli.py households --json
python3 skills/au-deposit-rates/scripts/cli.py institutions --month 2026-09
python3 skills/au-deposit-rates/scripts/cli.py total --month 2019-07 --json
```

- Choose `households` (personal and housing purposes), `institutions`
  (other counterparties) or `total` (combined). Specify a calendar month
  or omit it for the latest observation. One full CSV, four of 12 series per query.
- Give the monthly weighted averages as **percent per annum**. Keep the
  full title and sector. Outstanding covers all deposits, with separate
  at-call and term rows. Only term deposits have new business rates.
  Do not sum these series or give an advertised bank rate.
- Include the scope warning. The [workbook notes](https://www.rba.gov.au/statistics/tables/xls/f04-1-hist.xlsx)
  describe reporting authorised deposit-taking institutions with AUD 4 billion
  or more in deposits. Includes non-interest-bearing transaction accounts.
  Excludes offsets. The rates are indicative and may be revised.
- Return the row month, publication date, attribution, source URL and
  UTC retrieval time. `latest_data` is the newest month in the file
  even on historical queries. See [source notes](references/source-notes.md).

Source: RBA 2026 and Australian Prudential Regulation Authority.
[RBA terms](https://www.rba.gov.au/copyright/) apply to personal and commercial
use of financial data. Attribute the RBA with year, avoid implying endorsement
or improper use and disclose free RBA access if charging users. Third-party
material requires separate permission. [APRA copyright](https://www.apra.gov.au/copyright)
covers material on APRA's own site. Check permission for APRA contributions
before redistributing this table. The fixture uses synthetic percentages.

RBA robots.txt excludes search and some asset paths but allows the sources used here.
