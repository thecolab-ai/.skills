---
name: nz-visitor-spending
description: "Look up international visitor spending in New Zealand by country of residence or travel purpose from MBIE’s rolling annual survey. Includes spending by product such as accommodation and shopping, total, mean and median NZD spend per visitor and per day, and stay length. No domestic or regional totals."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Ministry of Business, Innovation and Employment"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://teic.mbie.govt.nz/teiccategories/datareleases/ivs-annual/"
  thecolab.allowed_domains: "teic.mbie.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# International visitor spending in New Zealand

Read MBIE’s [rolling annual International Visitor Survey](https://teic.mbie.govt.nz/teiccategories/datareleases/ivs-annual/).
Run in this directory. The first command lists all categories for the latest year.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --country Australia --json
python3 scripts/cli.py --purpose Business --year-ended 2026-09-30 --json
python3 scripts/cli.py --products --country UK --json
```

Choose a country of residence (including grouped markets) or main purpose
of travel. Use the source label or a common equivalent such as United States,
United Kingdom, holiday, vacation or visiting friends and relatives (VFR).
Keep the published label in the answer. These are separate breakdowns
of the same visitors. Never sum them or add aggregate rows to their parts.
Keep the dashboard’s “Asia” label. China appears separately only in some years.
MBIE revised 2024 weights and left 2023 unchanged.

Report the rolling 12 months ending on `meta.year_ended`. Adjacent periods
overlap. `available_year_ends` lists the choices and `latest_data` is the
newest year end in the file. `published` is MBIE’s calendar date and
`retrieved_at` is UTC. Figures are survey estimates in NZ dollars and days.
Distinguish total spend, spend per visitor and daily spend per visitor, and
keep means separate from medians. The summary provides no uncertainty
intervals. It does not cover domestic visitors or spending by NZ destination.

For expenditure by product, use `--products` with the same filters. Each
row gives the survey's total NZD spend on one product for that category.
The product file counts product rows in `total` and `returned`. Choose
`--country "All countries"` for national product figures.

Check `partial` and name any `skipped` observations or categories.
Null means unknown. `skipped_count` counts listed issues, `total` counts
readable category rows across both breakdowns in the selected year and
`returned` counts matches. One file, no paging.

Credit the Ministry of Business, Innovation and Employment (MBIE).
[MBIE copyright](https://www.mbie.govt.nz/copyright) specifies CC BY 4.0
by default with exclusions including third-party content. Its [IVS data
download](https://www.mbie.govt.nz/immigration-and-tourism/tourism-research-and-data/tourism-data-releases/international-visitor-survey-ivs/international-visitor-survey-data-download)
states CC BY 3.0 NZ. The chart file’s licence field is blank. Check before
redistributing. See [source notes](references/source-notes.md).
