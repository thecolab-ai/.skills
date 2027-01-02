---
name: au-credit-growth
description: "Look up Australian monthly and year-ended growth in housing, owner-occupier, investor, other personal, business and total credit in RBA D1. National growth rates only. Excludes loan balances and borrowing rates."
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
  thecolab.source_url: "https://www.rba.gov.au/statistics/tables/csv/d1-data.csv"
  thecolab.allowed_domains: "www.rba.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian credit growth

Use Python 3.10+ with Australia/Sydney time zone data from this directory.
Each call reads the entire [RBA D1 CSV](https://www.rba.gov.au/statistics/tables/csv/d1-data.csv).

```bash
python3 scripts/cli.py
python3 scripts/cli.py --month 2019-08 --json
python3 scripts/cli.py --month 2024-02
```

Omit `--month YYYY-MM` for the latest observation. All calls support
`--json`. Report the series ID and full title, month end, percentage,
publication date, source URL and UTC retrieval time. `meta.latest_data`
is the latest month end in the file even on a historical lookup.
Report returned versus expected series for the chosen month. When
`partial` is true, identify the month and series in each skipped entry
as unknown. Skips can concern other months.

- Monthly and 12-month growth are separate published percentages.
  D1 adjusts for seasonality and series breaks. Figures include
  securitisations and can be revised. These aggregates cover domestic
  financial intermediaries and exclude cross-border lending.
- Keep business and total series with and without selected financial
  businesses separate. Their coverage overlaps. The old Business and
  Total series ended in June 2019. Never splice series or derive growth
  from balances. This skill excludes the money supply columns.
- For historical changes to coverage see the [D1 workbook notes](https://www.rba.gov.au/statistics/tables/xls/d01hist.xlsx)
  and [source notes](references/source-notes.md).

Use the returned attribution with publication year. Source: RBA 2026 for
the filtered and reformatted fixture data.

[RBA Financial Data terms, section 5](https://www.rba.gov.au/copyright/)
allow personal and commercial use with attribution. Never imply RBA
endorsement. The RBA does not administer these figures as a benchmark.
Users bear the risk of use. Unlawful use and improper commercial exploitation
are prohibited, including deception and misattribution. If charging for
access, tell customers the RBA publishes the data free. Third-party material
requires permission or an applicable licence.

RBA robots.txt excludes search and some asset paths but allows the sources used here.
