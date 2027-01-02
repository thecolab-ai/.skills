---
name: au-milk-production
description: "Look up Australian milk production by state and month in the current Dairy Australia report. Returns monthly and July-to-date volumes in million litres, the prior season and published percentage changes. Excludes farmgate prices, drinking milk sales and forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Dairy Australia"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.dairyaustralia.com.au/en/industry-reports/production-and-sales-statistics"
  thecolab.allowed_domains: "www.dairyaustralia.com.au, assets.dairyaustralia.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian milk production

Run from the skill folder. For the latest month, get the national figure
and all six state rows, or select one state.

```sh
python3 scripts/cli.py --json
python3 scripts/cli.py --region vic
python3 scripts/cli.py --region nsw --month 2026-07 --json
```

- Use `--region` with AU, NSW, VIC, QLD, SA, WA or TAS. Australia includes
  all the states. Keep it separate when comparing rows.
- Use `--month YYYY-MM` only within the season in the latest workbook.
  The July example applies to the 2026/27 edition. All matches come back
  in one response. `meta.total` counts all state and national month rows
  published in this edition.
- Report the month and July through that month (YTD) separately in
  **million litres**, rounded to three decimal places. Each change is a
  percent against the same period a year earlier. The season runs July
  through June. Processors contribute voluntarily and figures can change
  retrospectively.
- Include the source, latest report month, UTC retrieval time and any
  stale flag. Never describe an old edition as current.

Credit [Dairy Australia](https://www.dairyaustralia.com.au/en/industry-reports/production-and-sales-statistics).
© Dairy Australia Limited. The [disclaimer](https://www.dairyaustralia.com.au/disclaimer)
describes general information and gives no guarantee of accuracy,
completeness or timeliness. No open licence identified. Check permission
before redistribution or commercial use. See [source notes](references/source-notes.md).
