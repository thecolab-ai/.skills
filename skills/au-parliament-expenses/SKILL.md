---
name: au-parliament-expenses
description: "Look up Australian federal parliamentarians’ quarterly office expenditure by electorate or surname from IPEA. Shows AUD totals and categories including staff travel from the quarterly expenses extract. Excludes separate repayments and adjustments files, personal transactions and live claims."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Independent Parliamentary Expenses Authority"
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
  thecolab.source_url: "https://data.gov.au/data/organization/ipea"
  thecolab.allowed_domains: "data.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian parliamentary expenses

Find quarterly work expenses in the Independent Parliamentary Expenses
Authority (IPEA) [open data](https://data.gov.au/data/organization/ipea).
Choose one published calendar quarter from 2022Q3. Use an exact CSV electorate
label or `--surname` with the exact surname, ignoring case. Use surname for
senators. Inspect all groups since surnames and electorates may be shared.

```sh
python3 skills/au-parliament-expenses/scripts/cli.py 2026Q3 --electorate Farrer --json
python3 skills/au-parliament-expenses/scripts/cli.py 2026Q3 --electorate Grayndler
python3 skills/au-parliament-expenses/scripts/cli.py 2026Q2 --electorate Calwell --json
```

- Report totals in AUD excluding GST and PAYG withholding. The sums cover
  matching rows from one expenses file, grouped by office code and role.
  Names retain variations in published titles. Category totals use signed
  amounts in dollars to two decimal places. An absent category is unknown.
- If `meta.partial` is true, report `skipped_records` and `skipped_ids`
  (CSV UniqueId values across the whole file, including non-matches).
  Matched row counts include skipped matches. Affected groups have a null
  total and no category sums. If a matching office code is missing, totals
  for that role are unknown across all offices.
- This is spending reported for an office, including staff travel. Expenses
  can be reported after departure. CSV labels can differ from the
  [IPEA summary](https://www.ipea.gov.au/reporting/expenditure). For example,
  the September 2026 file links two offices to Farrer, including a former
  member. These labels cannot establish current representation.
- No separate repayments or adjustments files are applied. Do not describe
  the results as net expenditure, personal spending or a finding about conduct.
- `latest_data` is the reporting period end. Dates are Australian calendar
  dates. The catalogue gives no offset for the file modification timestamp.
  Retrieval is UTC. Report the source row count, matched rows and group count.
- One metadata request and one CSV download (typically 10–15 MB). No paging.
  Exit 2 means invalid input or no matching label, 4 blocked or limited,
  5 unavailable including unpublished datasets, 6 changed or incomplete data.
  Leave amounts unknown on errors.

Credit IPEA via data.gov.au under [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
Link the returned dataset and label these sums as derived from its expenses
CSV. See [source notes](references/source-notes.md).
