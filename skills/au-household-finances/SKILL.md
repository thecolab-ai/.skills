---
name: au-household-finances
description: "Look up Australian household debt, housing debt and asset ratios to disposable income or assets by quarter in RBA Table E2. National aggregates only. Excludes personal borrowing limits and interest rates."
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
  thecolab.source_url: "https://www.rba.gov.au/statistics/tables/csv/e2-data.csv"
  thecolab.allowed_domains: "www.rba.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# RBA household finance ratios

Use Python 3.10+ with Australia/Sydney time zone data and network access.
Run from the skill folder.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --quarter 2025-Q4 --series BHFDDIT --json
python3 scripts/cli.py --quarter 1988-Q2
```

With no filters return all eight series for the latest observed calendar
quarter. Use `--quarter YYYY-Qn` for history, and copy a `--series` ID from
the listing. All commands support `--json`.

Report the series title, percentage, adjustment basis, source, quarter end,
publication date and UTC retrieval time. Include the CSV link and coverage.
`meta.latest_data` is the latest quarter end in the file, even for historical
queries. A null means unavailable. Report
`meta.partial` for pre-series blanks in a selected quarter or gaps anywhere
in the file. Quote `missing_count` and `missing_observations` for unexpected
gaps, which may concern a different quarter or series.
A single missing observation requested by ID gives an error.

These are national aggregates. Income is annualised household disposable
income before interest payments. The owner-occupier ratio excludes
unincorporated enterprises from debt and their gross mixed income from
income. The other debt and income measures include them. Keep the published
adjustment labels. See the [E2 workbook notes](https://www.rba.gov.au/statistics/tables/xls/e02hist.xlsx).

[RBA Financial Data terms, section 5](https://www.rba.gov.au/copyright/)
allow personal and commercial use with attribution. Never imply RBA
endorsement. The RBA does not administer these figures as a benchmark.
Users bear the risk of use. Unlawful use and improper commercial exploitation
are prohibited, including deception and misattribution. If charging for
access, tell customers the RBA publishes the data free. Third-party material
requires permission or an applicable licence.

Use the returned attribution with publication year. Credit the Australian
Bureau of Statistics for ABS series. The [ABS licence](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
is CC BY 4.0 for covered statistics. Data and fixtures are extracts with
filtering and date reformatting. No endorsement is implied.

See [source notes](references/source-notes.md) for quality checks.

RBA robots.txt excludes search and some asset paths but allows the sources used here.
