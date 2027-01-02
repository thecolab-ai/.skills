---
name: au-electricity-history
description: "Read recent Australian NEM trading day wholesale price highs, lows, negative intervals and peak demand by region or exact five-minute interval. No live dispatch, forecasts, billing or final settlement prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw,vic,qld,sa,tas"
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
  thecolab.source_url: "https://nemweb.com.au/Reports/Current/Public_Prices/"
  thecolab.allowed_domains: "nemweb.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian electricity price history

Use Python 3 to read a complete day of [AEMO NEM prices and demand](https://nemweb.com.au/Reports/Current/Public_Prices/).
Omit the region for all five regions. Choose NSW1 (including ACT), QLD1,
SA1, TAS1 or VIC1. WA and NT are outside the NEM.

```bash
python3 skills/au-electricity-history/scripts/cli.py
python3 skills/au-electricity-history/scripts/cli.py --region VIC1
python3 skills/au-electricity-history/scripts/cli.py --region QLD1 --end 04:00 --json
```

- Default to the latest report or use `--day YYYY-MM-DD` within the rolling
  directory (about two months). Give the trading day and actual date and
  time of each interval. Market time is fixed AEST (UTC+10). The 288
  five-minute intervals end from 04:05 through 04:00 the following day.
  Use `--end HH:MM` to look up one interval by its ending time.
- Quote regional reference prices in AUD/MWh, demand in MW, and counts in
  five-minute intervals. Extremes show the first occurrence of ties.
  Keep suspension and administered pricing flags with the figures.
  These next-day snapshots are subject to [price revisions](https://www.aemo.com.au/energy-systems/electricity/national-electricity-market-nem/data-nem/aggregated-data).
  Include the issue time and source link. Retrieval time is UTC.

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions)
allow use for any purpose with accurate attribution of AEMO and its material.
Confidential and third-party-owned commissioned reports are excluded.
Credit Australian Energy Market Operator, PUBLIC_PRICES, including the
fixture excerpt issued 23 December 2026 at 04:05:01 AEST.
See [source notes](references/source-notes.md) for validation limits.
