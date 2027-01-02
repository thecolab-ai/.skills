---
name: au-business-lending
description: "Look up Australian business finance outstanding by industry, month and small, medium or large business size in RBA D14.1. Includes loans, finance leases and bill acceptances. Excludes interest rates, new lending and national totals."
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
  thecolab.source_url: "https://www.rba.gov.au/statistics/tables/csv/d14.1-data.csv"
  thecolab.allowed_domains: "www.rba.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian business finance by industry

Run from this directory with Python 3.10+ and Australia/Sydney time zone data.
Every call reads the entire [RBA D14.1 CSV](https://www.rba.gov.au/statistics/tables/csv/d14.1-data.csv).

```bash
python3 scripts/cli.py --industry construction
python3 scripts/cli.py --month 2019-07 --industry fishing --size small --json
python3 scripts/cli.py --industry "other services"
```

All flags are optional. Omit `--month YYYY-MM` for the latest month.
Omit `--industry` for all industries or give a case-insensitive substring.
For example, “residential” matches both residential and non-residential
construction. Keep every matching label. Use `--size small`, `medium` or
`large` to restrict the results. All commands support `--json`.

Report the series ID, full industry, business size, outstanding balance
in AUD millions, selected month end, publication date, attribution, URL
and UTC retrieval time. `meta.latest_data` is the latest month end in
the file. Report returned versus expected series and the withheld count.

- The RBA withholds large-business figures for Public administration
  and safety and Other services. They appear as `withheld: true` with
  a null balance. Never estimate a missing value or sum to a national total.
- Independently, if `partial` is true, count and name the skipped months
  and series as unknown. Skips can concern other industries or months.
- Balances are original figures for finance outstanding to resident
  non-related businesses from reporting lenders. Definitions of business
  size changed during April 2023 to June 2024. The data are subject to
  reporting breaks. See [source notes](references/source-notes.md).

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
