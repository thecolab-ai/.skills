---
name: nz-child-support-tables
description: "Look up New Zealand Inland Revenue child support spending tables for the published April to March year. Return published income bands and expenditure wording by age group and number of children. No personal assessment, calculations or advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Inland Revenue"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.ird.govt.nz/child-support/how-much-you-might-get-or-pay/child-age-and-spending-levels"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Child support expenditure tables

Read [Inland Revenue’s current spending tables](https://www.ird.govt.nz/child-support/how-much-you-might-get-or-pay/child-age-and-spending-levels).

```bash
python3 scripts/cli.py
python3 scripts/cli.py --age 13plus --json
python3 scripts/cli.py --age "12 and under" --children 2 --json
```

- Default to both age groups or select `under13` or `13plus`. Quote the
  published income range, age group and child count heading with the
  expenditure text. Preserve NZ dollars, cents per dollar and thresholds.
- Use `--children 1`, `2` or `3+` to select one published column. Counts above three use the same 3 or more heading. Omit the option for all three columns. Age filters also accept “12 and under” and “13 and over”.
- Report the IRD table year alongside the coverage dates. If `meta.partial` is true, report `skipped_count` and the affected age groups and income bands in `skipped`.
- These tables describe spending levels used in IRD’s formula. Never
  present a figure as a payment or entitlement. For mixed ages refer to
  the separate IRD instructions using both tables and the total child count.
  Do not collect income, select a personal band or calculate amounts.
- Report the April–March coverage dates in New Zealand time. The page
  update (`latest_data`) and UTC retrieval time are separate. One page,
  six ranges per age group, no historical PDFs or pagination.
  See [source notes](references/source-notes.md).

Output and fixture adapt Inland Revenue material, © Crown copyright,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[IRD copyright conditions](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright)
require accuracy and acknowledgement and prohibit misleading or derogatory use.
Branding, images and third-party material are excluded.
