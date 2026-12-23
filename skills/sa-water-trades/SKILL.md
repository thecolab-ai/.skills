---
name: sa-water-trades
description: "Look up South Australian River Murray water allocation trades in zone 12. Returns approved monthly volumes, trade counts, median prices and volume weighted average prices in AUD per ML. Excludes water entitlement sales, live quotes and individual transactions."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Adelaide timezone data and network access for live data"
metadata:
  thecolab.category: "agriculture"
  thecolab.source_owner: "South Australian Department for Environment and Water"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://apps.waterconnect.sa.gov.au/dewcharts/water-trades-allocation-charts.html"
  thecolab.allowed_domains: "apps.waterconnect.sa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# South Australian River Murray allocation trades

Use [WaterConnect's Summary of Allocation Trades](https://apps.waterconnect.sa.gov.au/dewcharts/water-trades-allocation-charts.html)
for approved trades within, into and out of South Australia's **zone 12**.
Run from the skill folder. One request may take 15–30 seconds.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --month 2025-11
```

By default list July through the current month in Adelaide. Use
`--month YYYY-MM` for one calendar month in the dashboard's eight water
seasons. Report the month, trade count, volume in megalitres (ML) and the
median and volume weighted average price (VWAP) in Australian dollars per ML.
Keep partial months marked. `meta.latest_data` is the latest month showing
activity in the feed, even for a historical query.

Prices are supplied by applicants and exclude zero-priced trades.
Volumes include environmental trades. The summary uses different periods
and coverage from the dashboard's headline price and rolling median.
Use the published net inflow: rounded volumes may not add up.
No precise last update time is given. Treat null values as unknown.
This is no indication of an executable price or available water.

Credit South Australian Department for Environment and Water, WaterConnect.
The [portal footer](https://www.waterconnect.sa.gov.au/) specifies
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with exceptions
for the Piping Shrike emblem, images and trademarked material.
See [source notes](references/source-notes.md).
