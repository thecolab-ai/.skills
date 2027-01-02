---
name: au-lng-shipments
description: "Look up Australian east coast LNG shipment dates and reported volumes in petajoules by plant and month. Delayed AEMO records only, no live vessel tracking or cargo counts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "gladstone"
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
  thecolab.source_url: "https://nemweb.com.au/Reports/Current/GBB/GasBBLNGShipments.CSV"
  thecolab.allowed_domains: "nemweb.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# LNG shipments on Australia's Gas Bulletin Board

Read [AEMO LNG Shipments](https://nemweb.com.au/Reports/Current/GBB/GasBBLNGShipments.CSV)
with Python 3. Default to the latest reported month or select YYYY-MM.
Filter by exact plant name or ID. The three plants in this file are
QCLNG LNG Plant (544272), Australia Pacific LNG (544273) and GLNG (Curtis Island) (544276).

```bash
python3 skills/au-lng-shipments/scripts/cli.py
python3 skills/au-lng-shipments/scripts/cli.py --month 2026-10 --facility 544273 --json
```

- Quote the reported departure date, plant and volume in petajoules (PJ).
  Dates use the published calendar days in Queensland (AEST, UTC+10).
  Submission dates refer to acceptance of the published version. Retrieval uses UTC.
- Keep the month and last available shipment date visible. Monthly publication
  lags departures. Coverage is unknown, especially at the edges of the file.
  A zero-volume record does not establish a sailing. Never count records as cargoes.
- `reported_sum_pj` sums only the displayed records. Missing plants have unknown
  volume. No Western Australian data, cargo destinations or vessel schedules.
  [Coverage and freshness](references/source-notes.md).

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions)
allow use for any purpose with accurate attribution of AEMO and its material.
Confidential and third-party-owned commissioned reports are excluded.
Credit Australian Energy Market Operator, Gas Bulletin Board LNG Shipments,
including the fixture of September and October 2026 records.
