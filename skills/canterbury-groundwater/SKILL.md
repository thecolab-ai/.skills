---
name: canterbury-groundwater
description: "Look up groundwater readings by Environment Canterbury well number in New Zealand. Returns dated water levels in metres relative to the measuring point, ground offset and measurement types. Excludes ownership, water quality and forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Environment Canterbury"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.ecan.govt.nz/data/well-search"
  thecolab.allowed_domains: "www.ecan.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Canterbury groundwater levels

Use a known well number from [Environment Canterbury Well Search](https://www.ecan.govt.nz/data/well-search).
From the repository root, return the newest ten observations or choose a positive limit.

```bash
python3 skills/canterbury-groundwater/scripts/cli.py M35/2960
python3 skills/canterbury-groundwater/scripts/cli.py M35/1110 --limit 3 --json
```

- Cite the well number, reading date, type, download URL and retrieval time.
  Give the signed level in metres relative to the **measuring point**.
  Negative means below it, positive above. Include the separate ground
  offset as printed. Do not convert to depth below ground or sea level.
- Report stale flags, unknown types, omissions and limits. A partial result
  shows the newest **usable** reading. The newest source row may be unreadable.
  No reading does not establish that a well is dry.
- [Council copyright terms](https://www.ecan.govt.nz/info/copyright)
  restrict use to personal, informational and non-commercial purposes
  unless the council gives written permission.
- [Source notes](references/source-notes.md) explain counts and dates.
  Output uses `scripts/provenance.py`. Run `scripts/test_contract.py`
  offline and `scripts/smoke_test.py` for one live download.
