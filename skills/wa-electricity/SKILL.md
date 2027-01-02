---
name: wa-electricity
description: "Fetch Western Australian wholesale electricity reference trading prices for the South West Interconnected System (SWIS) from AEMO. Use for the latest published completed WEM trading day, all 48 half-hours in Perth time. Excludes real-time dispatch, forecasts, retail tariffs and other WA grids."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Australian Energy Market Operator (AEMO)"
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
  thecolab.source_url: "https://data.wa.aemo.com.au/public/market-data/wemde/referenceTradingPrice/current/"
  thecolab.allowed_domains: "data.wa.aemo.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WA wholesale electricity prices

Run the standard-library Python CLI for all half-hour reference trading
prices for the most recently completed Wholesale Electricity Market day.
Coverage is the South West Interconnected System, including Perth.

```bash
python3 skills/wa-electricity/scripts/cli.py
python3 skills/wa-electricity/scripts/cli.py --json
```

- Quote the trading day and actual interval start with each price in
  Australian dollars per megawatt-hour (AUD/MWh). Keep negative prices.
- The day runs from 08:00 to 08:00 the next morning, AWST (UTC+08:00,
  no daylight saving). The last 16 half-hours fall on the following
  calendar date. `meta.latest_data` is the last interval's start.
- [AEMO's current file](https://data.wa.aemo.com.au/public/market-data/wemde/referenceTradingPrice/current/)
  can lag the rollover at 08:00. If the file is stale or incomplete,
  report prices as unavailable. This download does not provide the
  in-progress trading day. Prices can be revised.
- See [source notes](references/source-notes.md) for definitions, checks
  and how to run the tests.

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions)
allow use of AEMO material for any purpose with accurate attribution of the
material and author. Confidential documents and third-party-owned commissioned
reports are excluded. Credit the Australian Energy Market Operator (AEMO),
WEM Reference Trading Price file for the stated day. The test extracts are
from the 22 December 2026 file and its directory.
