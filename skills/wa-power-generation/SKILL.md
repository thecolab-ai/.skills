---
name: wa-power-generation
description: "Read Western Australian SWIS facility generation and withdrawal data from the most recent published WEM trading day. Returns signed SCADA energy in MWh by facility for the day or one five-minute interval. No real-time MW or settlement meter data."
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
  thecolab.source_url: "https://data.wa.aemo.com.au/public/market-data/wemde/facilityScada/current/"
  thecolab.allowed_domains: "data.wa.aemo.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Western Australian facility generation

Use Python 3 and the standard library to read [AEMO's current facility SCADA file](https://data.wa.aemo.com.au/public/market-data/wemde/facilityScada/current/)
for the South West Interconnected System. Omit filters for signed daily
MWh by facility. Use the exact facility code, ignoring case. Select
one five-minute period by its start in 24-hour AWST.

```bash
python3 skills/wa-power-generation/scripts/cli.py --facility ALBANY_WF1
python3 skills/wa-power-generation/scripts/cli.py --facility YANDIN_WF1 --start 07:55 --json
```

- Quote the trading day and actual interval dates. The day begins at
  08:00 in Western Australia (UTC+8 year-round). Starts from 00:00
  through 07:55 fall on the following calendar date. A new file may
  lag day end. Retrieval is UTC.
- Keep MWh and the reported sign. Daily totals add all 288 signed
  observations and can include negative values. These are SCADA readings.
  Settlement quantities, gross generation and unlisted sites are unknown.
  See [source notes](references/source-notes.md).

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions)
allow use for any purpose with accurate attribution of AEMO and its material.
Confidential and third-party-owned commissioned reports are excluded.
Credit Australian Energy Market Operator, WEM Facility SCADA, including
the fixture excerpt for the 22 December 2026 trading day.
