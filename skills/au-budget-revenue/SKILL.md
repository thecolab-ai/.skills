---
name: au-budget-revenue
description: "Australian federal Budget Paper No. 1 receipts and revenue by financial year. Find GST, company tax, income tax, fuel excise and other published cash or accrual amounts and estimates. Includes published shares of GDP for major categories. Annual budget vintage only, no monthly outcomes or MYEFO."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Government Department of the Treasury"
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
  thecolab.source_url: "https://budget.gov.au/content/bp1/index.htm"
  thecolab.allowed_domains: "budget.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Government budget receipts and revenue

Read [Budget Paper No. 1, Statement 5](https://budget.gov.au/content/bp1/index.htm)
and its selected public CSV. From the library root with Python 3.10+ use
a financial year (July to June, `2026-27` or `2026/27`). Two requests with no paging.

```bash
python3 skills/au-budget-revenue/scripts/cli.py cash 2026-27 --match GST
python3 skills/au-budget-revenue/scripts/cli.py accrual 2026-27 --match 'Company tax' --json
python3 skills/au-budget-revenue/scripts/cli.py cash 2024-25 --match 'Total receipts'
python3 skills/au-budget-revenue/scripts/cli.py cash 2026-27 --gdp --match 'Total receipts' --json
```

- Choose `cash` for receipts or `accrual` for revenue. Report the exact
  category, basis, units, selected year and **estimate** flag.
  Preserve the source's positive refund amount with its deduction label.
  Rows include subtotals and totals. Never sum them.
- Amounts default to AUD millions (`aud_millions`). Use `--gdp` for Treasury’s
  published percentage of GDP (`percent_gdp`). The percentage tables group
  categories differently and do not break out GST separately. Use the exact
  labels from the selected table.
- Omit `--match` for all categories. Otherwise use a case-insensitive
  substring or GST for goods and services tax. `returned` counts matches,
  `total` counts categories in the selected table. When `complete_table` is
  false, report `skipped_count` and the category names in `skipped`.
- Quote the budget year (`meta.latest_data`) and source. These figures are
  as published in that budget. Later updates, including MYEFO and final
  outcomes, can differ. Flag past budgets when `past_budget_year` is true
  in Australia/Sydney. Retrieval is UTC. The CSV has no update timestamp.
  See [source notes](references/source-notes.md).

© Commonwealth of Australia. The [Treasury legal notices](https://budget.gov.au/legal-notices.htm)
provide [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) except the
Commonwealth Coat of Arms, Budget logo and third-party material. Retain
the attribution and identify changes. Output selects a financial year and filters categories.
