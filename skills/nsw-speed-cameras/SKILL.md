---
name: nsw-speed-cameras
description: "Find New South Wales, Australia fixed and red-light speed camera listings by road, suburb, council or map box. Includes school zone and tunnel flags and published map geometry. Excludes mobile operations and live enforcement."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "Transport for NSW"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://govmapbox-static.prod.cds.transport.nsw.gov.au/safer-roads-map/speed_cameras_data.csv"
  thecolab.allowed_domains: "govmapbox-static.prod.cds.transport.nsw.gov.au,www.transport.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW fixed and red-light speed camera locations

Run from the skill folder. Read the [Transport for NSW map](https://www.transport.nsw.gov.au/roadsafety/topics-tips/speeding/enforcement-cameras/speed-camera-locations-map) and any separately listed map omissions.

```bash
python3 scripts/cli.py --suburb Parramatta --kind red-light
python3 scripts/cli.py --road 'Sydney Harbour Tunnel' --json
python3 scripts/cli.py --bbox 151.0333,-33.9073,151.0334,-33.9072 --format geojson
```

Combine filters. Road matches part of a name. Suburb and council match a whole name in the comma-separated source fields, ignoring case. Kind takes `fixed` or `red-light`. No filters reads all listings. Use `--json` or `--format json` for rows, `--format geojson` for features. A local WGS84 box (west,south,east,north in degrees) includes points and intersecting tunnel lines, including edges. Full lines are returned.

**Coverage and data date are unknown.** Always report partial coverage, source URL, retrieval time (UTC), matching and total listing counts and the source count of unmapped notices. A listing need not be a single camera. Keep the road, suburb, type, direction, notes and school zone and tunnel flags as published. Unmapped notices have null geometry, ID, flags and council. Box and council filters therefore exclude them. Search their road or suburb separately. No mobile deployments, operating hours or enforcement status. Absence establishes nothing about a road.

Credit © State of New South Wales (Transport for NSW), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Legal terms](https://www.transport.nsw.gov.au/about-us/legal) exclude branding, third-party material and media such as photos. Results and fixture join, trim and reformat public records. The map data host returned 403 for robots.txt so its directives are unknown. See [source notes](references/source-notes.md).

Transport for NSW robots.txt excludes /search/, outside the camera map page used here.
