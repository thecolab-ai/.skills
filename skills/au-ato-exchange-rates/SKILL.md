---
name: au-ato-exchange-rates
description: "Australian Taxation Office monthly average foreign exchange rates and quote counts by currency code and month for 2025-26 and 2026-27. Foreign units per Australian dollar. No conversions, rate selection advice, annual or daily rates."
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
  thecolab.source_url: "https://www.ato.gov.au/tax-rates-and-codes/foreign-exchange-rates-overview"
  thecolab.allowed_domains: "www.ato.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Monthly foreign currency averages published by the ATO

Use Python 3.10+ and Australia/Sydney time zone data from the repository root.
Enter the calendar month and currency code. One request reads the corresponding
[2025–26](https://www.ato.gov.au/tax-rates-and-codes/foreign-exchange-rates-monthly-2026-financial-year)
or [2026–27](https://www.ato.gov.au/tax-rates-and-codes/foreign-exchange-rates-monthly-2027-financial-year) table page.

```bash
python3 skills/au-ato-exchange-rates/scripts/cli.py 2026-11 NZD --json
python3 skills/au-ato-exchange-rates/scripts/cli.py 2026-03 PHP
python3 skills/au-ato-exchange-rates/scripts/cli.py 2026-07 PGK --json
```

- Use a completed calendar month in the covered years. Publication can
  lag. Available codes are CAD, CNY, EUR, HKD, INR, IDR, JPY, MYR, TWD,
  NZD, PHP, SGD, KRW, CHF, THB, GBP, USD and VND. PGK is listed only
  in 2026–27. Codes are mapped to the ATO currency names.
- Quote the monthly average as **foreign currency units per AUD 1**.
  Preserve the decimal string and the number of quotes. Do not invert
  the rate, convert amounts or decide whether an average applies.
  The [ATO overview](https://www.ato.gov.au/tax-rates-and-codes/foreign-exchange-rates-overview)
  identifies the Reserve Bank of Australia as the underlying source.
- Include the selected month (`meta.month`), page update date, source
  and UTC retrieval time. `latest_data` is the last covered month on
  that page. Counts refer to currencies for the month. No paging.
  See [source notes](references/source-notes.md).

© Australian Taxation Office for the Commonwealth of Australia. The
[ATO copyright notice](https://www.ato.gov.au/about-ato/using-our-website/copyright-notice)
permits copying, adaptation, modification, transmission and distribution
without suggesting ATO or Commonwealth endorsement. Results filter by month and currency
and normalise whitespace.
