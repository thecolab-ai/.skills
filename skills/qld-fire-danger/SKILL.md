---
name: qld-fire-danger
description: "Look up the Queensland Fire Department four-day fire danger map by fire weather district and date in Australia. Includes published ratings and map processing times in AEST. Excludes fire bans, incident alerts, numeric indices and safety advice. Non-commercial internal or personal use only."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Queensland Fire Department"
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
  thecolab.source_url: "https://services1.arcgis.com/vkTwD8kHw2woKBqV/arcgis/rest/services/BOM_Fire_Danger_Ratings_Public_View_/FeatureServer/0/query?where=1%3D1&outFields=*&returnGeometry=false&f=json"
  thecolab.allowed_domains: "services1.arcgis.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland fire danger ratings

For personal or internal non-commercial use only. Run from this directory

```bash
python3 scripts/cli.py
python3 scripts/cli.py --district "Central West" --json
```

- Read all four dates shown on the [QFD fire danger map](https://www.fire.qld.gov.au/prepare/bushfire/fire-danger-ratings).
  Use `--district` with a full label, ignoring case. Add `--date YYYY-MM-DD`
  for one of the returned dates. Unknown districts and dates fail.
- Forecasts can start tomorrow. Use the actual dates in AEST (UTC+10 all year).
  Preserve the district, date, exact rating including `No Rating`, attribution,
  map processing time, retrieval time and source link. The map provides no
  separate forecast issue time.
- Forecasts can change. Fire bans, safety, incident warnings and numerical
  indices cannot be inferred. No address or polygon lookup.
- The CLI reads one statewide map layer. `meta.feed_total` counts district
  days before local filtering and `paging_complete` covers the one response.

## Terms

© State of Queensland (Queensland Fire Department). © Bureau of Meteorology.
[QFD copyright](https://www.fire.qld.gov.au/copyright) covers QFD material
under CC BY 4.0 with exceptions including third-party rights. The layer
credits the Bureau. Follow [Bureau copyright](https://www.bom.gov.au/copyright)
for these ratings. Unless separately permitted, use only personally or
inside your organisation, without commercial use or redistribution.

See `references/source-notes.md` for timestamp checks. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for one live query.
