---
name: nsw-payroll-tax
description: "Australian payroll tax in New South Wales. Look up Revenue NSW's published standard annual tax-free threshold and rate by financial year or monthly registration thresholds by month length. No liability, grouping or entitlement calculation."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Revenue NSW"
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
  thecolab.source_url: "https://www.revenue.nsw.gov.au/taxes-duties-levies-royalties/payroll-tax/lodge-and-pay-returns/thresholds-and-rates"
  thecolab.allowed_domains: "www.revenue.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW payroll tax rates and thresholds

Run from the skill folder. Read the Revenue NSW payroll tax page and
return one of its two threshold tables or one published annual row.

```sh
python3 scripts/cli.py annual
python3 scripts/cli.py monthly --json
python3 scripts/cli.py 2023-24 --json
```

- `annual` covers the July–June years on the page. A year such as `2025-26`,
  `2025–26` or `2025/2026` selects one row. Give both the standard annual tax-free threshold
  in AUD and the tax rate as a percentage.
- `monthly` returns the registration thresholds for the current year by
  number of days in the month. These serve a separate purpose from the
  annual threshold. No prior monthly tables are provided.
- Report the NSW and total Australian wage context. Grouping, interstate
  wages and part-year employment can affect entitlement. Do not decide
  registration, calculate tax or assume a business gets the full threshold.
- Quote the financial year, source URL and page update date. Current year
  is checked in Australia/Sydney. Retrieval is UTC. Counts refer to rows
  returned and available in the requested table. Neither table has paging.
  If `partial` is true, report `skipped_count` and `skipped` across both
  tables. Never fill gaps using an adjacent year or month length.
  See [source notes](references/source-notes.md).

[Revenue NSW terms](https://www.revenue.nsw.gov.au/terms) permit unamended
personal, in-house or non-commercial use. Other uses, including alteration,
transmission or commercial reproduction, require written permission.
Branding is excluded. © State of New South Wales.

Revenue NSW’s robots.txt excludes /search, outside this lookup.
