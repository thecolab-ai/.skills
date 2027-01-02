---
name: au-feed-prices
description: "Look up Australia's latest regional dairy feed prices for hay, straw, feed grains and meals. Dairy Australia weekly delivered estimates in AUD per tonne excluding GST. No farm quotes, trading advice or export benchmarks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Dairy Australia"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.dairyaustralia.com.au/industry-reports/hay-and-grain-reports"
  thecolab.allowed_domains: "www.dairyaustralia.com.au, assets.dairyaustralia.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian dairy feed prices

Run from the skill folder. Each lookup reads one workbook linked on
[Dairy Australia's hay and grain page](https://www.dairyaustralia.com.au/industry-reports/hay-and-grain-reports).

```sh
python3 scripts/cli.py hay --region Gippsland
python3 scripts/cli.py grain --region "Central Districts" --json
python3 scripts/cli.py grain --variety wheat --json
```

- Choose `hay` (includes straw) or `grain` (includes meals). Region
  and variety accept case-insensitive substrings. Omit both to list all
  series. Total counts all workbook series for this report, including
  unavailable ranges. Each call returns all matches.
- Quote the low and high in **AUD per tonne excluding GST** with
  the region, variety and weekly report date. These are indicative
  delivered prices for dairy farms. Keep the basis and source credit.
  No grower bids, transaction prices, recommendations or forecasts.
- Use WEEKLY DATA labels. The Central Districts SA oats column in the
  18 December 2026 grain report sits under a different summary heading.
  The corresponding weekly PDF also identifies it as oats.
- A null range is unknown. Show the workbook URL and UTC retrieval
  time. Flag a report over 21 days old as stale. Reports appear around
  40 times per year and may skip weeks.

© Dairy Australia Limited. The [disclaimer](https://www.dairyaustralia.com.au/disclaimer)
provides general information without guarantees of accuracy, completeness or
timeliness. No open licence found. Check permission for commercial use or
redistribution. See [source notes](references/source-notes.md).
