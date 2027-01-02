---
name: au-earthquakes
description: "Find recent Australian earthquakes from Geoscience Australia’s seven-day catalogue by minimum magnitude or map box. Returns origin times, epicentres, depths, magnitude scales, review status and event links. Excludes historical searches, warnings and predictions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Geoscience Australia"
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
  thecolab.source_url: "https://earthquakes.ga.gov.au/geoserver/earthquakes/wfs"
  thecolab.allowed_domains: "earthquakes.ga.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Recent Australian earthquakes

Read the [Earthquakes@GA](https://earthquakes.ga.gov.au/) seven-day layer.
Run from the skill folder.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --min-magnitude 3
python3 scripts/cli.py --bbox 144,-39,147,-37 --format geojson
```

- Reports GA events flagged as located in Australia, including some offshore
  events. Sorted by origin time, newest first. Times are UTC. Quote the
  event link, description, preferred magnitude with scale, depth in km
  and evaluation status. The magnitude is unitless. Estimates can change
  during [review](https://www.ga.gov.au/scientific-topics/community-safety/data-and-products/neac).
- Local filters combine. `--min-magnitude` uses GA's rounded magnitude
  (inclusive, -10 to 10). `--bbox minLon,minLat,maxLon,maxLat` uses inclusive
  epicentre containment in WGS84 decimal degrees. GeoJSON returns longitude,
  latitude points. These points cannot show the extent of shaking.
- `meta.latest_data` is the latest origin in the Australian layer before
  filtering. `generated_at` is the server response time. Neither establishes
  when monitoring was last operational. `feed_total` counts Australian events
  before local filters. `returned` counts matches. Keep the coverage warning.
  Missing listings cannot establish that no event occurred.

## Source and reuse

[Geoscience Australia copyright and disclaimer](https://www.ga.gov.au/copyright)
specifies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) for covered
material. Exceptions include logos, the Commonwealth Coat of Arms, content
with specific terms and third-party material. Keep the credit and related
notices and identify filtering and reformatting. The trimmed two-event WFS
fixture is credited to © Commonwealth of Australia (Geoscience Australia) 2026.

See `references/source-notes.md` for the layer, time checks and errors.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.
