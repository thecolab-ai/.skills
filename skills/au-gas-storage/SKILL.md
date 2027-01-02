---
name: au-gas-storage
description: "Fetch Australian east coast natural gas storage levels by facility and gas day from the AEMO Gas Bulletin Board. Look up Iona UGS, Dandenong LNG, Moomba Storage and other reported stocks in TJ with separate cushion gas. Excludes WA, capacity and forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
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
  thecolab.source_url: "https://nemweb.com.au/Reports/Current/GBB/GasBBActualFlowStorageLast31.CSV"
  thecolab.allowed_domains: "nemweb.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian gas storage

Read the Australian Energy Market Operator (AEMO)
[Gas Bulletin Board daily report](https://nemweb.com.au/Reports/Current/GBB/GasBBActualFlowStorageLast31.CSV)
with Python 3. Use the first command for all storage facilities on the latest
reported gas day. Filter by exact facility name or ID. Add `--day YYYY-MM-DD`
for a recent gas day within the displayed range.

```bash
python3 skills/au-gas-storage/scripts/cli.py
python3 skills/au-gas-storage/scripts/cli.py --facility "Iona UGS" --json
```

- Quote the gas day as published under the applicable contract or market
  rules. Update times use AEST (UTC+10 year-round), retrieval uses UTC.
- Report held gas in terajoules (TJ). Cushion gas, retained to maintain
  pressure, is reported separately. Neither field gives capacity.
- A reporting day can be partial. Mention any missing facilities or fields
  in `meta.missing_or_incomplete`. Never treat an unknown or null as zero.
  [Coverage and freshness](references/source-notes.md).

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions)
allow use for any purpose with accurate attribution of AEMO and its material.
Confidential and third-party-owned commissioned reports are excluded.
Credit Australian Energy Market Operator, Actual Flow And Storage Last 31,
including the fixture of storage rows for 21 and 22 December 2026.
