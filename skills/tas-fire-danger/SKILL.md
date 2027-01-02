---
name: tas-fire-danger
description: "Look up Tasmania Fire Service fire danger ratings and Fire Behaviour Index forecasts by district and local date in Australia. Includes the issue time and covered dates, which can start tomorrow. Excludes total fire bans, incident warnings and safety advice. Personal non-commercial use only."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Hobart zoneinfo and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Tasmania Fire Service"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.fire.tas.gov.au/fire-danger-rating/summary/"
  thecolab.allowed_domains: "www.fire.tas.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tasmania fire danger ratings

For personal, non-commercial viewing only. From this directory run

```bash
python3 scripts/cli.py
python3 scripts/cli.py --district "King Island" --json
```

- Read all four published days for all eleven fire weather districts.
  `--district` accepts a complete district name, ignoring case. Add
  `--date YYYY-MM-DD` for one of the returned Hobart dates. Unknown
  districts and dates outside the forecast fail.
- Report the exact district, local date, danger label and unitless Fire
  Behaviour Index together. Keep the issue time, retrieval time and source
  with the result. Preserve the published label `No Rating` literally.
- The [TFS forecast](https://www.fire.tas.gov.au/fire-danger-rating/summary/)
  may start tomorrow. Use only its dated periods. Each starts at local
  midnight and ends at the next midnight in Australia/Hobart (AEST or AEDT).
  Forecasts may change. This lookup omits bans, current incidents, warning
  areas and instructions.
- `meta.feed_total` counts district days before local filtering. The page
  contains a single statewide forecast without paging.

## Reuse

© Tasmania Fire Service. The [TFS copyright statement](https://www.fire.tas.gov.au/Show?pageId=colCopyright)
limits use to personal non-commercial viewing and copying for yourself.
Do not redistribute the data. The legacy terms page can be offline.
The forecast identifies BOM as its source. No forecast data is bundled.

See `references/source-notes.md` for checks. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for a live check.
