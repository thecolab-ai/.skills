---
name: act-playgrounds
description: "Locate Canberra and ACT public playgrounds in Australia by suburb, name, shade, parking or map area. Read ACT Government shade descriptions, parking labels and asset edit dates. Does not verify equipment, accessibility, shade at a particular time or current opening."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Australian Capital Territory"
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
  thecolab.source_url: "https://services1.arcgis.com/E5n4f1VY84i0xSjy/ArcGIS/rest/services/ACTGOV_Playground_Assets_Point/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com,www.actmapi.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT playgrounds

Run from the skill folder. This point layer covers playgrounds owned or
managed by the relevant ACT directorate. Private, federal or other agencies'
sites may be absent. Points are approximate.

```bash
python3 scripts/cli.py --suburb Banks
python3 scripts/cli.py --shade good --parking 'Disabled parking' --limit 2 --json
python3 scripts/cli.py --bbox 149.09,-35.48,149.10,-35.46 --format geojson
```

- Combine whole `--suburb`, `--name` substring in name or location and
  `--bbox minLon,minLat,maxLon,maxLat` (WGS84 decimal degrees).
- Match whole source labels ignoring case. `--shade` includes GOOD, FAIR,
  POOR, MODERATE, NO SHADE, SURROUNDING TREES and SHADE STRUCTURE ADJACENT.
  `--parking` includes CARPARK, ON STREET, OFF STREET and DISABLED PARKING.
  Missing values mean unknown. Repeat the label with its description and
  record date. Do not infer accessibility, actual shade or available spaces.
- ACTIVE is a register entry. Current opening and equipment condition are
  unknown. All timestamps are UTC. Canberra observes Australia/Sydney time
  including daylight saving.
- Results are sorted by asset ID. Report the total and use `--limit`
  (1–100, default 20) and `--offset` with `meta.next_offset` until null.

[ACTGOV Playground Assets Point](https://www.arcgis.com/home/item.html?id=d34822bd71404805a3d59160d503bae6)
from ACTmapi © Australian Capital Territory. Filtered and reformatted.
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The additional
[ACTmapi terms and disclaimer](https://www.actmapi.act.gov.au/terms-and-conditions)
apply on access. Information is supplied without warranty and use is at
your own risk. Retain creator credit, source link, modification history
and notice of these terms and disclaimer when sharing.

See `references/source-notes.md` for completeness and dates. Run
`scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.
