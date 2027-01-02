---
name: gisborne-bridge-repairs
description: "Look up bridge and large culvert repairs in Gisborne and Tairāwhiti, New Zealand. Search the council map by road, site, area, event, category or phase for project category, phase, event and estimated completion quarter. No road opening, access, load limit or safety conclusions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "gisborne"
  thecolab.place: "gisborne"
  thecolab.category: "transport"
  thecolab.source_owner: "Gisborne District Council"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://services2.arcgis.com/Z0aWguFDHESYteHT/arcgis/rest/services/GDC_RemediationTrackerBridges_Master_26092024_PublicView/FeatureServer/0"
  thecolab.allowed_domains: "services2.arcgis.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gisborne Bridge Repairs

Check the [Gisborne District Council project map](https://www.gdc.govt.nz/services/roads/bridge-repair-works)
for bridge and large culvert remediation.

```bash
python3 scripts/cli.py --road Wharekopae
python3 scripts/cli.py --site 'Mata (Huiarua)' --json
python3 scripts/cli.py --category 'Destroyed Bridges' --event Gabrielle --json
python3 scripts/cli.py --bbox 177.6,-38.55,177.62,-38.53 --format geojson
```

Omit filters for the full layer. Text filters match substrings, ignoring
case, macrons and quotes. Dashes, brackets and full stops separate words.
`Rd` matches `Road`. Use `--phase` for the work stage and `--category` for
the council grouping. Combined filters must all match. Bounding boxes
use local inclusive point containment in WGS84 decimal degrees, west, south,
east, north. GeoJSON implies machine output with longitude before latitude.

Keep category and phase together even when they seem inconsistent. Report
the event and the map’s estimated completion quarter where present. Null
means unknown. Implausibly early dates carry an issue. A completion estimate
does not say that a road is open, a crossing is usable or funding is approved.
For posted restrictions use gisborne-bridge-limits or nz-local-road-closures.

Report each edit time, the latest readable edit across the layer and retrieval
time. Include any `meta.skipped_count` and `meta.skipped_ids`. These apply
to the whole layer before filtering. The layer includes some sites the council
explicitly labels as non-bridge projects.
Local dates use Pacific/Auckland. Records may be stale even after a recent
edit. JSON uses `results` and `meta` from `scripts/provenance.py`, or a
FeatureCollection with `meta`. See [source notes](references/source-notes.md)
for coverage, checks and failures.

© Gisborne District Council. The [terms](https://www.gdc.govt.nz/terms-and-conditions)
allow non-commercial personal or internal business use and accurate
informational reproduction with copyright and source credit. No sale,
commercial exploitation, misleading or derogatory use. Marks and logos
require permission. No separate licence is shown on the public layer.

ArcGIS refused robots.txt with HTTP 403, so its crawler rules could not be verified.

A null ID list requires a separate count of zero for the same query. Inconsistent counts exit 6.
