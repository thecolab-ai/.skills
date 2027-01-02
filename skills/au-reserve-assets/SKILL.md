---
name: au-reserve-assets
description: "Read Australian official reserve assets by month in AUD and USD and the AUD values of foreign exchange, gold and other holdings. Excludes transaction flows, gold tonnage and foreign currency liquidity."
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
  thecolab.source_url: "https://www.rba.gov.au/statistics/tables/csv/a4-data.csv"
  thecolab.allowed_domains: "www.rba.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian official reserve assets

Use Python 3.10+ and time zone data from this directory. Read the
[RBA A4 CSV](https://www.rba.gov.au/statistics/tables/csv/a4-data.csv) for the
latest month or a specific month since July 1969.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --month 1969-07
python3 scripts/cli.py --month 2024-03
```

- Quote the reported month-end date, currency, millions, publication
  date, source URL, attribution and UTC retrieval time. Use the printed
  total. The AUD components can differ from it due to rounding.
- The USD total begins in July 1976. Gold is a value. Other includes
  Special Drawing Rights and the IMF reserve position. Coverage has
  changed. Check [source notes](references/source-notes.md) before
  comparing dates. Keep these holdings distinct from the balance sheet.
- Report the returned series count, partial flag and unavailable or
  skipped entries. Skips can apply to other months in the file.
  Never fill gaps by subtraction or currency conversion.

[RBA Financial Data terms, section 5](https://www.rba.gov.au/copyright/)
permit personal and commercial use with attribution and without any
suggestion of endorsement. The RBA prohibits improper commercial
exploitation, including misattribution and charging for access without
telling customers that the RBA publishes the data free. Third-party
material requires its own permission or applicable licence. The RBA
does not administer these figures as a financial benchmark.

Source: RBA 2026 for the trimmed CSV fixture.

RBA robots.txt excludes search and some asset paths but allows the sources used here.
