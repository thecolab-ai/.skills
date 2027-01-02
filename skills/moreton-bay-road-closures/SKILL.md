---
name: moreton-bay-road-closures
description: "Check City of Moreton Bay, Queensland, Australia weather-related road closure reports by road, suburb or map box. Returns reported point status, reason and update age. No route, safety or passability verdict."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "moreton-bay"
  thecolab.category: "transport"
  thecolab.source_owner: "City of Moreton Bay"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://services-ap1.arcgis.com/152ojN3Ts9H3cdtl/arcgis/rest/services/RoadClosureProdView/FeatureServer/0"
  thecolab.allowed_domains: "services-ap1.arcgis.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Moreton Bay weather closure reports

Run from the skill folder. Never infer safety or access from a label or
absence of reports. The layer includes old records and some pedestrian
crossings. Coverage of state roads is incomplete.

```bash
python3 scripts/cli.py --road 'W James Road'
python3 scripts/cli.py --suburb Bongaree --road 'Fourth Avenue' --json
python3 scripts/cli.py --bbox 152.823,-27.106,152.826,-27.103 --format geojson
```

- Combine a road name substring, exact suburb, and optional `--status`
  Open, Closed or Unconfirmed. Case, accents and curly apostrophes
  are ignored. Rd, Hwy, Ave, St and Dr after a name also match the full
  road type. A bounding box selects
  points on or inside west,south,east,north in WGS84 decimal degrees.
  Omit filters for all points. JSON and GeoJSON return all matches.
- Quote the reported status, road, suburb, location description, reason,
  update time (Queensland AEST), UTC retrieval time, source and warning.
  A reason can persist after reopening. Do not treat Open as confirmation.
  Report each crossing separately. Reference labels can repeat.
  Check `location` for extra detail when `description` is blank.
- `meta.total` counts source points, `returned` counts matching points.
  Include `meta.skipped_count` and `meta.skipped` for any unreadable points.
  `latest_data` is the newest known update among matches, absent if none
  are dated. Keep any unknown times explicit. Flag updates at least 60
  minutes old as stale, a CLI caution threshold. The feed can lag even
  within the hour. See `references/source-notes.md`.

Credit [City of Moreton Bay, Weather Impacted Road Closures](https://www.arcgis.com/home/item.html?id=d8584e5e84f34ce2b646df254a81050c)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Filters, projection, time conversion and age flags added.
