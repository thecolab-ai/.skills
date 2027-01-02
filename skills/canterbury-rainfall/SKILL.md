---
name: canterbury-rainfall
description: "Look up measured rainfall in Canterbury, New Zealand by rain gauge or region. Use for the last hour, daily columns and the published seven-day total including today. Excludes ESNZ and NIWA gauges, forecasts and flood advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Environment Canterbury"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.ecan.govt.nz/data/rainfall-data"
  thecolab.allowed_domains: "www.ecan.govt.nz"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Canterbury rain gauges

Use the northern and southern [rainfall lists](https://www.ecan.govt.nz/data/rainfall-data)
for measured millimetres. Environment Canterbury [limits use](https://www.ecan.govt.nz/info/copyright)
to personal, informational and non-commercial purposes unless the council
gives written permission.

Run from the repository root. Match part of a name or an exact numeric
gauge ID. Name matching ignores accents and apostrophes and accepts Mt, Mt. or Mount. Spaces can stand for slashes or dashes. A literal slash also matches. Omit the site for all gauges or the region to check both tables.

```bash
python3 skills/canterbury-rainfall/scripts/cli.py --site Akaroa
python3 skills/canterbury-rainfall/scripts/cli.py --region south --site 315510 --json
```

- Give the full gauge name, council detail link (`site_url`), last sample and age. Retain the source’s
  NZ standard time (UTC+12) even in summer. The year and age are inferred.
- Preserve the table labels. Today can be incomplete. The seven-day total
  includes today. The last hour can overlap today. Never add those figures,
  infer exact daily cutoffs or turn a blank into zero.
- Report unknown fields, omitted gauges and stale or future timestamps.
  The council includes partner readings. ESNZ and NIWA labels are excluded.
  No forecasts, warnings or safety assessments.
- See [source notes](references/source-notes.md) for time and coverage.
  JSON uses `scripts/provenance.py`. Run `scripts/test_contract.py` offline and
  `scripts/smoke_test.py` for one live northern table.

Environment Canterbury robots.txt excludes /search, which this lookup avoids.

The CLI reads the rainfall lists and avoids the RainfallData path excluded in robots.txt.
