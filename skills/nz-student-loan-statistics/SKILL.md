---
name: nz-student-loan-statistics
description: "Compare New Zealand and overseas student loan borrower counts, nominal balances, repayments and overdue amounts by quarter, plus median balance, compliance and overdue penalties and interest. Inland Revenue statistics only. No account lookup or personal payment rules."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Inland Revenue"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.ird.govt.nz/about-us/tax-statistics/statistics-on-the-student-loan-scheme/datasets-for-student-loan-statistics"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand student loan statistics

Read [Inland Revenue’s quarterly workbook](https://www.ird.govt.nz/about-us/tax-statistics/statistics-on-the-student-loan-scheme/datasets-for-student-loan-statistics)
for a national snapshot, including New Zealand-based and overseas-based borrowers.

Run from this directory. The default is the latest quarter. Select a quarter
end in March, June, September or December from 30 September 2012 onwards.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --quarter 2026-06-30 --json
python3 scripts/cli.py --quarter 2024-03-31 --details --json
```

- Counts are people. A borrower has drawn on the scheme and has yet to
  repay in full. Overdue borrowers are a subset.
- Monetary amounts are **NZ dollars**, rounded to cents from the stored
  workbook values. Nominal balances include unpaid principal, penalties,
  interest and fees. The median covers all borrowers together.
- Repayments are receipts during the quarter. The two location figures
  cover direct payments only. `direct_total` plus `employer_deductions`
  gives the combined measure. The other tables, including overdue
  repayments, are quarter-end snapshots.
- Use `--details` to add two measures to the usual six. `compliance` reports the percentage meeting repayment obligations for each location and overall. `overdue_detail` gives the assessed amount, combined penalties and interest, and published total in NZD per group. These totals overlap `overdue_repayments`.
- Quote `quarter_ended` for the data, `latest_data` for the newest workbook
  quarter and `page_updated` for the listing date. Dates use the New Zealand
  calendar. Retrieval is UTC.
- One workbook, no paging. `total` counts the requested measures and
  `returned` counts verified tables. Report `partial`, any `skipped` tables
  and `warnings`. When totals disagree with components, keep the published
  values and flag the discrepancy. Do not silently correct them.

These are aggregate statistics. Personal balances, repayment rules and a split of penalties from interest are outside this lookup.
See [source notes](references/source-notes.md).

Credit Inland Revenue and acknowledge Crown copyright. [CC BY 4.0 with
exclusions](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright)
requires accurate reproduction without derogatory or misleading use.
Logos, emblems, trademarks, design elements, photography and imagery are
excluded. See also the [conditions of use](https://www.ird.govt.nz/about-this-site/conditions-of-use).
