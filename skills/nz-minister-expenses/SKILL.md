---
name: nz-minister-expenses
description: "Look up what New Zealand government ministers spent on travel and accommodation each quarter: Wellington accommodation, out-of-Wellington accommodation, domestic flights, surface travel (Crown cars, taxis) and Cabinet-approved international travel. Get figures by minister, party or the whole Executive from the Department of Internal Affairs' quarterly disclosures, September 2014 onwards. Excludes ordinary MPs' Parliamentary Service expenses, ministers' credit card statements, salaries and individual trips."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Department of Internal Affairs"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.dia.govt.nz/Ministers-expense-releases-recent-disclosures"
  thecolab.allowed_domains: "www.dia.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Ministers' travel and accommodation expenses

Run from the repository root with Python 3.10+.

```bash
python3 skills/nz-minister-expenses/scripts/cli.py ministers --party "NZ First"
python3 skills/nz-minister-expenses/scripts/cli.py minister Luxon --last 4 --json
python3 skills/nz-minister-expenses/scripts/cli.py totals --ending 2025-12 --json
python3 skills/nz-minister-expenses/scripts/cli.py quarters
```

Without `--ending` the newest quarter is used. `--ending` takes the month a quarter ends in (03, 06,
09 or 12). `--last` reads up to 12 quarters, one file each. Files from September 2014 on are read.
Older quarters exist only as `.xls`: the command exits 7 and gives the link.

## Reading the answer

- Amounts are New Zealand dollars for the quarter, rounded to cents, excluding GST and fringe benefit tax.
- `internal_subtotal` is DIA's own subtotal of the four domestic categories. `international_travel` is separate.
  Do not present the sum as DIA's figure.
- A quarter's figures can include late invoices from earlier quarters. Negative values are refunds or credits.
- Surface travel covers the minister, spouse and staff. International travel can cover accompanying
  people and tickets bought ahead. Always pass on `notes`, which are DIA's footnotes for that row.
- `null` with an entry in `no_figure` means DIA printed a dash or words, such as "Allocated Crown Owned
  Property". It is not zero.
- `check` marks a row whose published categories do not add up to its published subtotal.
- `conflict` in `meta.quarters` means that the file's own title names another period than DIA's page. Say so.
- After a change of government one file has two tables with different dates. Read `period_start` and `period_end`.
- A minister who is not in the quarter gives no results, and `listed_names` shows who is.
- `partial` with `skipped` names quarters or rows that could not be read.

## Not covered

Ministers' [credit card statements](https://www.dia.govt.nz/Ministers-expense-releases) are a separate
release that repeats some of these costs, so never add the two. MPs' expenses are published by the
Parliamentary Service. Portfolios and diaries are in `nz-ministers`.

## Terms

[CC BY 4.0](https://www.dia.govt.nz/Copyright). Credit the Department of Internal Affairs in writing,
reproduce accurately and do not use its logo. DIA's robots.txt excludes PDFs and site search. This skill reads
two index pages and the spreadsheets. Layout details are in [source notes](references/source-notes.md), and
`scripts/smoke_test.py` runs a live check.
