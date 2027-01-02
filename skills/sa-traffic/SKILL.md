---
name: sa-traffic
description: "Look up roadworks by road or suburb in South Australia, including published hours, speed limits and lane closures from Traffic SA. Includes incidental incident records with incomplete coverage. No live route or safety assessment."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.category: "transport"
  thecolab.source_owner: "Department for Infrastructure and Transport, South Australia"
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
  thecolab.source_url: "https://maps.sa.gov.au/arcgis/rest/services/DPTIExtTransport/TrafficSAOpenData/MapServer/0"
  thecolab.allowed_domains: "maps.sa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Traffic SA

Run from the skill folder. This site refused connections from Europe and
New Zealand during testing. Use an Australian connection.

```bash
python3 scripts/cli.py --suburb Adelaide --limit 2
python3 scripts/cli.py --road "South Road" --limit 2 --json
python3 scripts/cli.py --suburb Adelaide --bbox 138.62,-35,139,-34 --limit 1 --format geojson
```

- Supply a local road substring or an exact suburb, or both. Names ignore
  case. Side streets are shown separately and do not match the road filter.
  Keep the suburb, side street, direction and work description together.
- Report the listed time window as written. Assume South Australian local
  time (ACST UTC+09:30 or ACDT UTC+10:30 in daylight saving). No offset or
  feed refresh time is supplied. Retrieval time is UTC. A listed window can
  be future or expired and does not establish a continuous restriction.
- Quote the lane and speed labels. Numeric speeds are in km/h. A null is
  unknown. The source label `None` for lanes is distinct from a null.
- This layer mainly lists roadworks. Its incident coverage is partial.
  The catalogue describes metropolitan Adelaide, though the feed also
  includes some regional works. No statewide completeness, road clearance
  or current activity can be inferred.
- `--bbox minLon,minLat,maxLon,maxLat` applies local inclusive containment
  to WGS84 points in degrees. A point does not show the full affected length.
  `--format geojson` returns a FeatureCollection. `--json` gives `meta` and
  `results`. Report total matches and any truncation. Limit defaults to 20
  (1–1000), ordered by source ID. IDs can change with each refresh.

Credit the Department for Infrastructure and Transport, South Australia,
[Roadworks and Incidents](https://data.sa.gov.au/data/dataset/roadworks-and-incidents-real-time-information)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Results are filtered, fields renamed and locations requested in WGS84.
See `references/source-notes.md` for access and count checks.
