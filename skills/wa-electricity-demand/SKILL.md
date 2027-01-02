---
name: wa-electricity-demand
description: "Read Western Australia SWIS operational demand and signed withdrawal in MW from AEMO. Get the live estimate or a published trading day of five-minute readings. No forecasts, facility output or local power status."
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
  thecolab.source_url: "https://data.wa.aemo.com.au/public/market-data/wemde/operationalDemandWithdrawal/realTime/OperationalDemandAndWithdrawalEstimate.json"
  thecolab.allowed_domains: "data.wa.aemo.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Western Australia electricity demand

Get AEMO's live estimate for the South West Interconnected System (SWIS)
or select a completed trading day using Python 3.

```bash
python3 skills/wa-electricity-demand/scripts/cli.py
python3 skills/wa-electricity-demand/scripts/cli.py --day 2026-12-21 --start 07:55 --json
```

- Report operational demand and operational withdrawal separately in MW.
  Preserve the withdrawal sign. No household consumption, local outages,
  generation breakdown or forecast.
- Give the reading type, source URL, as-at time in AWST (UTC+8 year-round)
  and retrieval time in UTC. Live estimates have no interval start.
- For historical five-minute averages use `--day YYYY-MM-DD` from
  2023-10-01. Publication can lag. Omit `--start` for all 288 intervals.
  Times before 08:00 fall on the **following** calendar date. A missing
  file means readings are unavailable. [Verification](references/source-notes.md).

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions)
allow use for any purpose with accurate attribution of AEMO and its material.
Confidential and third-party-owned commissioned reports are excluded.
Credit Australian Energy Market Operator, WEM Operational Demand and
Withdrawal, including the fixture readings from 21 and 23 December 2026.
