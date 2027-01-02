---
name: au-gas-facilities
description: "Read Australian gas production facility supply or power station, large user and LNG export plant demand in TJ for recent gas days by state, location, facility name or ID. Excludes pipelines, storage, household usage and shipment volumes."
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
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian gas production and major users

Read facility-level reports from the Australian Energy Market Operator (AEMO)
[Gas Bulletin Board](https://nemweb.com.au/Reports/Current/GBB/GasBBActualFlowStorageLast31.CSV).

```bash
python3 skills/au-gas-facilities/scripts/cli.py production --facility Longford
python3 skills/au-gas-facilities/scripts/cli.py power --state VIC --json
python3 skills/au-gas-facilities/scripts/cli.py lng --location "Curtis Island"
```

- Choose `production` for reported gas supply. For demand choose `power` for gas-powered generators, `industrial` for the board's large users or `lng` for LNG export plants. All quantities are terajoules (TJ) of gas. Electricity output and shipment volumes are outside scope.
- Optional filters are `--state`, exact `--facility` or `--location` name or ID, and `--day YYYY-MM-DD` within the rolling report. The default is the latest gas day with a reported quantity for the selection. Report the warning if the file has a newer day (`latest_data`). Add `--json` for structured output.
- Cite AEMO, report URL, gas day and UTC retrieval time. Gas days follow the applicable contract or market rules. Participant submission times are AEST (UTC+10 all year).
- Report missing facilities and any skips in the partial-file warning. Invalid rows are identified by line, facility and gas day. Coverage only compares the selected day with facilities observed in the file. A zero is a published value. An absent report is unknown. The list excludes pipelines, storage and compressors and cannot establish total market demand.

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions) allow use for any purpose with accurate attribution of AEMO and its material. Confidential and third-party-owned commissioned reports are excluded. Credit Australian Energy Market Operator, Actual Flow And Storage Last 31, including the [trimmed fixture](references/source-notes.md).

A complete CSV header followed by a line ending and no records returns an empty list. Coverage and measurements remain unknown. Malformed files fail validation.
