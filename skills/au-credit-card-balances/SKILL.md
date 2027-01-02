---
name: au-credit-card-balances
description: "Australian personal and commercial credit and charge card balances, amounts accruing interest, repayments, limits, accounts and cards on issue by month. Original RBA C1.2 series for larger issuers, including published series breaks. No per-person, bank or account data."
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
  thecolab.source_url: "https://www.rba.gov.au/statistics/tables/csv/c1.2-data.csv"
  thecolab.allowed_domains: "www.rba.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian credit and charge card balances

Run from the library root with Python 3.10+ and Sydney time zone data.
Read both personal and commercial card categories in [RBA C1.2](https://www.rba.gov.au/statistics/tables/csv/c1.2-data.csv).

```bash
python3 skills/au-credit-card-balances/scripts/cli.py --json
python3 skills/au-credit-card-balances/scripts/cli.py --month 2025-11
python3 skills/au-credit-card-balances/scripts/cli.py --month 2026-09 --json
```

- Omit the month for the latest observation. Preserve the month, series
  IDs and units. Original monthly series for larger Australian issuers.
  Unadjusted figures can be revised. No individual balances or rates.
- Counts are **thousands**. One account may have several cards.
  Active accounts had a customer-initiated transaction that month.
  Amounts are **AUD millions**. Repayments include interest and charges.
  From March 2008 balances accruing interest also include balances subject
  to penalty fees. Approved limits include unused amounts and exclude
  charge cards without explicit limits. See [RBA notes](https://www.rba.gov.au/statistics/tables/xls/c01-2-hist.xlsx).
- Include `meta.breaks.notices` for the requested month. Read the affected
  series and details before interpreting changes. These notices cover the
  whole table and can refer to other measures. An empty notice list does not
  establish comparability. Smaller reporting breaks can be omitted.
- Quote both URLs and UTC retrieval times. `latest_data` is the latest
  month in C1.2 and `breaks.latest_data` is the most recent listed break.
  Two CSVs with no paging. See [source notes](references/source-notes.md).

## Reuse and verification

[Copyright and Disclaimer Notice, sections 2–5 and 7](https://www.rba.gov.au/copyright/)
applies to the data separately from the code licence. Attribute as
`Source: RBA [year]`. Personal and commercial use are subject to the RBA's
conditions and disclaimers. Do not imply endorsement, misattribute, use
unlawfully or exploit improperly. If charging for access, tell customers the
RBA publishes the data free. Third-party material requires separate permission.
The RBA does not administer its other financial data as a benchmark.

RBA robots.txt excludes search and some asset paths but allows the sources used here.
