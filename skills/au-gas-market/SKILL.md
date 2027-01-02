---
name: au-gas-market
description: "Fetch Australian wholesale natural gas prices for Sydney, Brisbane and Adelaide from AEMO's Short Term Trading Market (STTM). Use for daily ex ante hub prices in AUD/GJ across the latest seven published gas days. Excludes retail bills, ex post prices, Victoria and WA."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw,qld,sa"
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
  thecolab.source_url: "https://nemweb.com.au/Reports/Current/STTM/int651_v1_ex_ante_market_price_rpt_1.csv"
  thecolab.allowed_domains: "nemweb.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Short Term Trading Market gas prices

Use the Python 3 standard-library CLI for the seven gas days in the current
[AEMO INT651 report](https://nemweb.com.au/Reports/Current/STTM/int651_v1_ex_ante_market_price_rpt_1.csv).
It lists the newest day first. Filter by `--hub` ADL (Adelaide), BRI
(Brisbane) or SYD (Sydney). Use `--day YYYY-MM-DD` with a date from the
output for a single gas day.

```bash
python3 skills/au-gas-market/scripts/cli.py
python3 skills/au-gas-market/scripts/cli.py --hub SYD --json
```

- Quote the gas day, hub and **ex ante** wholesale price in AUD per
  gigajoule. This is the day-ahead price. The latest published day can be
  tomorrow. Do not equate it with today's gas day or a household tariff.
- The [gas day](https://www.aemo.com.au/energy-systems/gas/short-term-trading-market-sttm/market-operations)
  starts at 06:00 AEST (UTC+10 all year). Use the date label in the file
  even during daylight saving. `meta.reported_at` is the report timestamp,
  `latest_data` the final gas day covered and `retrieved_at` the UTC fetch time.
- Preserve the administered price and cap flags. A dash or null indicates
  no value supplied. See [field definitions](references/source-notes.md).

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions)
allow use for any purpose with accurate attribution of AEMO and its material.
Confidential and third-party-owned commissioned reports are excluded.
Credit Australian Energy Market Operator, INT651 Ex Ante Market Price report,
including the 23 December 2026 fixture with unused columns removed.
