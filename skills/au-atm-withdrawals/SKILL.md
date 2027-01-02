---
name: au-atm-withdrawals
description: "Look up Australian monthly ATM cash withdrawal counts and values, including domestic, overseas, independent operator and card breakdowns from RBA C4.1. Original series only. No fees, ATM locations or personal account data."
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
  thecolab.source_url: "https://www.rba.gov.au/statistics/tables/csv/c4.1-data.csv"
  thecolab.allowed_domains: "www.rba.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian ATM withdrawals

Run from the skill folder with Python 3.10+ and system time zone data.
Each invocation reads one public [RBA C4.1 CSV](https://www.rba.gov.au/statistics/tables/csv/c4.1-data.csv).
No sign-in or caching.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --month 2002-01
```

Omit `--month` for the latest recorded month or use YYYY-MM.
Add `--json` for structured output.

- For withdrawals **in Australia**, use CACWTAWN (thousands of
  withdrawals) and CACWTAWV (AUD millions), available from March 2008.
  These include withdrawals using overseas-issued cards. ATM owner
  charges are excluded from withdrawal values.
- Debit totals include overseas withdrawals. Independent operator and
  own-institution breakdowns overlap other series. Do not sum them.
  Independent operator figures do not identify fee-paying transactions.
- Report the exact series, unit, month end, publication date, source URL,
  UTC retrieval time, returned count and RBA attribution. These are
  original, unadjusted series. Check the returned series breaks link
  before comparing months.
- Earlier months have fewer measures. If partial, report skipped
  observations and keep missing values unknown, including nulls.

[RBA Financial Data terms, section 5](https://www.rba.gov.au/copyright/)
permit personal and commercial use with attribution and without any
suggestion of endorsement. The RBA prohibits improper commercial
exploitation, including misattribution and charging for access without
telling customers that the RBA publishes the data free. Third-party
material requires its own permission or applicable licence. The RBA
does not administer these figures as a financial benchmark.

Source: RBA 2026 for the filtered and reformatted fixture.
See [source notes](references/source-notes.md) for coverage dates.

RBA robots.txt excludes search and some asset paths but allows the sources used here.
