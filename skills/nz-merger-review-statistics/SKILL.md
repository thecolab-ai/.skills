---
name: nz-merger-review-statistics
description: "How many mergers the New Zealand Commerce Commission cleared, declined or saw withdrawn each year since 2000/01, and the average working days its decisions took. Also merger authorisations, investigations, restrictive trade practice authorisations and collaborative activity clearances. Use for NZ merger clearance numbers, approval rates or review times. Totals only: not for a named merger or its status, how to apply, overseas investment approvals, or how long a new application will take."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Commerce Commission"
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
  thecolab.source_url: "https://www.comcom.govt.nz/about-us/strategic-planning-and-accountability-reporting/mergers-and-trade-practices-statistics/"
  thecolab.allowed_domains: "www.comcom.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand merger review statistics

Reads two year-by-year tables that the Commerce Commission publishes as PDFs.

```bash
# Merger clearances, authorisations and investigations: last full year and any half year since
python3 scripts/cli.py mergers
python3 scripts/cli.py mergers --section clearances --year 2021/22
python3 scripts/cli.py mergers --section clearances --year all --json
# Trade practice authorisations and collaborative activities
python3 scripts/cli.py trade-practices --section collaborative --year all
```

`--section` for `mergers` is `clearances`, `authorisations` or `investigations`. For
`trade-practices` it is `authorisations` or `collaborative`. `--year` is `latest`, `all` or a
financial year such as `2024/25`. Every command takes `--json`.

## Reading the answer

- A financial year runs from 1 July to 30 June. A period marked HY is a half year. Never
  compare it with a full year or call it "last year".
- The tables are updated late. Say which period `latest_data` ends.
- `value: null` can mean N/A, a blank, or that the process did not exist yet. See
  `published`. It is not zero.
- An average with a `remark` is printed as 0 in the source because nothing was decided.
- Applications decided include withdrawn ones. Say so if you work out a share cleared.
- Averages can rest on one or two cases.
  They do not predict how long a new case will take.
- SOI is a Statement of Issues. SOUI is a Statement of Unresolved Issues.
- `total_all_years` is the Commission's own figure: a sum for counts, an average for days.
- If `meta.partial` is true, say what `skipped_reasons` lists.

Exit codes: 2 bad year or section, 4 blocked, 5 network failure, 6 changed page or table.

For a named merger or case use `nz-comcom`.

Reuse: Commerce Commission material is [CC BY 4.0](https://www.comcom.govt.nz/using-our-website/copyright/)
unless marked as a third party's. Attribute the Commission.

Table structure and checks: `references/source-notes.md`.
