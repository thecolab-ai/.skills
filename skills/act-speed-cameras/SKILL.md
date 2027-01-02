---
name: act-speed-cameras
description: "Look up ACT, Australia speed and red light camera sites by street, code, camera type or map area in the Access Canberra register. Includes mobile sites and decommission dates. No live deployments or operating status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "transport"
  thecolab.source_owner: "Access Canberra, ACT Government"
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
  thecolab.source_url: "https://www.data.act.gov.au/Transport/Traffic-speed-camera-locations/426s-vdu4"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT speed cameras

Use Python 3.10+ from the skill folder.

```bash
python3 scripts/cli.py --street "Hindmarsh Drive" --type point-to-point
python3 scripts/cli.py --code 0004 --json
python3 scripts/cli.py --type fixed --bbox 149,-35.3,149.2,-35 --limit 2 --format geojson
```

- Search the Access Canberra register. Combine a case-insensitive description
  substring (`--street`), exact camera location code (`--code`, keep leading
  zeroes) and type (`mobile`, `fixed`, `point-to-point` or `red-light`).
  Red light sites here are combined red light and speed cameras. The separate
  source field `location_code` can differ from `camera_location_code`.
- Report rows, including repeated codes and historical entries. Keep the
  decommission date with its own row. A null date means no date supplied.
  Never infer current operation, deployments or complete road coverage.
- The CLI checks a single register download against its metadata. Results
  sort by camera location code. Report total matches, register gaps and
  truncation. Limit defaults to 20 (1–5000). JSON contains meta and results.
- The optional `--bbox minLon,minLat,maxLon,maxLat` uses inclusive point
  containment locally in WGS84 degrees. It excludes missing and suspect
  points. GeoJSON returns a FeatureCollection with null geometry where
  needed. A point cannot describe a whole road segment.
- Cite the register update (`meta.latest_data`) and UTC retrieval time.
  Decommission dates are ACT calendar dates, without a time of day.
  The register update says nothing about when each site was last checked.

Credit [Access Canberra, ACT Government](https://www.data.act.gov.au/Transport/Traffic-speed-camera-locations/426s-vdu4)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Data is filtered and formatted with suspect coordinates withheld.
See `references/source-notes.md` for completeness and coordinate checks.
