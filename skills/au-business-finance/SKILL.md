---
name: au-business-finance
description: "Look up outstanding finance to Australian businesses by industry and business size for a given month in RBA D14.1. Includes the published total and coverage changes. No interest rates, individual borrowers or loan offers."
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
  thecolab.source_url: "https://www.rba.gov.au/statistics/tables/csv/d14.1-data.csv"
  thecolab.allowed_domains: "www.rba.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Business finance outstanding by industry

Run in this directory with Python 3.10+ and system time zone data.
Each invocation reads one public [RBA D14.1 CSV](https://www.rba.gov.au/statistics/tables/csv/d14.1-data.csv).
No sign-in or cache.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --industry construction
python3 scripts/cli.py --month 2023-03 --industry 'public administration' --json
```

Omit `--month` for the latest recorded month or use YYYY-MM since
July 2019. Optional `--industry` matches part of a name ignoring case.
Omit it to list all industries. Add `--json` for structured output.

- Quote outstanding amounts in AUD millions at month end, with the
  small, medium and large categories and series IDs. This is a stock
  of finance. Do not interpret it as new lending.
- The national total in metadata applies across industries even with
  a filter. From April 2023 it excludes all financial businesses,
  although the CSV heading still says selected financial businesses.
  Follow the [workbook notes](https://www.rba.gov.au/statistics/tables/xls/d14-1-hist.xlsx).
  Do not sum industries or infer suppressed figures.
- Keep the size definitions and coverage notice with each answer.
  Cite source URL, month end, publication date, UTC retrieval time,
  attribution and returned versus total industries. When partial,
  report any unpublished series and skipped observations. Null is
  unknown. The source does not publish large business figures for
  Public administration and safety or Other services.

[RBA Financial Data terms, section 5](https://www.rba.gov.au/copyright/)
permit personal and commercial use with attribution and without any
suggestion of endorsement. The RBA prohibits improper commercial
exploitation, including misattribution and charging for access without
telling customers that the RBA publishes the data free. Third-party
material requires its own permission or applicable licence. The RBA
does not administer these figures as a financial benchmark.

Source: RBA 2026 and © Australian Prudential Regulation Authority 2024
for the filtered and reformatted fixture. [APRA terms](https://www.apra.gov.au/copyright)
apply CC BY 4.0 to covered material with exceptions including logos
and third-party content. See [source notes](references/source-notes.md).

RBA robots.txt excludes search and some asset paths but allows the sources used here.
