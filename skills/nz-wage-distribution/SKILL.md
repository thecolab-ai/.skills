---
name: nz-wage-distribution
description: "Look up how many New Zealand individuals received wage and salary income in each annual pay band and the total NZD millions they received for a March year. Includes published decile and top percentile boundaries. Inland Revenue PAYE statistics include part-year earners. No personal tax estimates or hourly rates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Inland Revenue"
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
  thecolab.source_url: "https://www.ird.govt.nz/about-us/tax-statistics/revenue-refunds/wage-salary-distributions/wage-and-salary-statistics-datasets"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand wage and salary distribution

Read [Inland Revenue’s annual workbook](https://www.ird.govt.nz/about-us/tax-statistics/revenue-refunds/wage-salary-distributions/wage-and-salary-statistics-datasets)
for the number of people and their gross wage and salary income by band.
Run from this directory. The default is the newest March year.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --year 2022 --json
python3 scripts/cli.py --year 2026 --band 'Over $1 million' --json
python3 scripts/cli.py --year 2025 --quantiles --json
```

Use both published band endpoints for the year or its open-ended label.
Currency signs and commas are optional. For example, `over 150k` matches
`Over $150,000` where published. Labels are in NZ
dollars. The amount beside each count is the combined income of that band
in **millions of NZ dollars**. Band widths and top bands change. Some
neighbouring labels share an endpoint. Report `shared_label_boundaries_nzd`
and avoid assigning an exact salary at a shared boundary.

Use `--quantiles` without `--band` for March 2019 onwards. Quote the
upper boundary in NZD and group income in NZD millions. Decile 5 ends
at the median. Percentiles 91–100 subdivide decile 10. Avoid adding
these groups to the deciles. Decile 10 and percentile 100 are open-ended.
`total` counts groups in this mode. No per-group headcounts are supplied.

Use `year_ended` for the selected period, `latest_data` for the newest year
in the workbook and `page_updated` for the listing date. Dates are New Zealand
calendar dates and retrieval is UTC. The file includes part-year and part-time
earners and children with PAYE earnings. Years through March 2015 use sample
estimates. From 2016 the figures use the full population. Do not treat
these as full-time salaries, hourly rates, all taxable income or tax advice.

One workbook, no paging. `total` counts bands before filtering, `returned`
counts matches and `published_total` covers the whole March year. Report
`partial`, any `skipped` labels and `warnings`. The 2022 income bands
do not sum exactly to the published total. Use Inland Revenue’s total as given.
See [source notes](references/source-notes.md) for revisions and exclusions.

Credit Inland Revenue and acknowledge Crown copyright. [CC BY 4.0 with
exclusions](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright)
requires accurate reproduction without derogatory or misleading use.
Logos, emblems, trademarks, design elements, photography and imagery are
excluded. See also the [conditions of use](https://www.ird.govt.nz/about-this-site/conditions-of-use).
