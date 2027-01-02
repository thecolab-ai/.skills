---
name: linz-data-service
description: "Get New Zealand land records from LINZ: the parcel, title numbers, property boundary or building outlines at a point or in a map area, and every street address in an area. Also search the LINZ Data Service catalogue for layers, licences, tags and download services (addresses, parcels, imagery, hydrography, roads). No key needed. Never returns owner names. To find one address by its text, or get its coordinates, use nz-place."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Toitū Te Whenua LINZ"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://data.linz.govt.nz/services/api/v1/"
  thecolab.allowed_domains: "data.linz.govt.nz,services.arcgis.com"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# LINZ Data Service

## Goal

Find and inspect public LINZ Data Service catalogue records and advertised services and query public mirror features without logging in.

## CLI

```bash
python3 skills/linz-data-service/scripts/cli.py search address --json
python3 skills/linz-data-service/scripts/cli.py layer 123113 --json
python3 skills/linz-data-service/scripts/cli.py services 123113
python3 skills/linz-data-service/scripts/cli.py feature-layers --json
python3 skills/linz-data-service/scripts/cli.py features primary-parcels --bbox 174.735,-36.905,174.745,-36.875 --limit 5 --format geojson
python3 skills/linz-data-service/scripts/cli.py features primary-parcels --lat -37.97 --lon 175.42 --json
python3 skills/linz-data-service/scripts/cli.py features titles --lat -36.8716 --lon 174.7746 --json
python3 skills/linz-data-service/scripts/cli.py features property-boundaries --lat -36.8716 --lon 174.7746 --json
python3 skills/linz-data-service/scripts/cli.py features addresses --bbox 174.774,-36.872,174.775,-36.871 --json
python3 skills/linz-data-service/scripts/cli.py features building-outlines --bbox 174.735,-36.905,174.745,-36.875 --limit 5 --json
```

Commands:

- `search QUERY [--limit N] [--json]` - search public LDS layers
- `layer ID [--json]` - layer metadata, licence, tags, permissions, description
- `services ID [--json]` - advertised OGC/Koordinates service templates and auth requirements

- `feature-layers [--json]` - verified mirror availability and data edit times
- `features DATASET (--bbox minLon,minLat,maxLon,maxLat | --lat LAT --lon LON) [--limit N] [--format geojson] [--json]` - WGS84 features that touch the area or cover the point

| Dataset | What you get |
|---|---|
| `primary-parcels` | legal description, title numbers, survey and calculated area (m²) |
| `titles` | title number, status, type, estate, issue date, count of owners |
| `property-boundaries` | whole properties, which can span several parcels: legal description, titles, council valuation reference, area (m²) |
| `addresses` | every address point in a `--bbox` (not `--lat/--lon`) |
| `building-outlines` | building shapes from aerial imagery |

**Finding an address by its text is in the `nz-place` skill**, which also gives council and census areas. Pass its
`lat` and `lon` here.

**Owners:** no command returns an owner's name, and the open LINZ layers don't hold them. `number_owners` is a count.
For names, order the title from LINZ. A legal description can include an old grant or block name; that is the land's
name, not its owner.

Feature queries use the keyless `services.arcgis.com/xdsHIIxuCWByZiCB` mirror.
Bboxes are at most 1 degree wide/high. Defaults return 100 features; the limit
is capped at 2000, with bounded paging, an exact matching count and a `truncated` flag.
Intersecting polygons keep their original boundaries; they are not clipped.
`--format geojson` emits a FeatureCollection; `--json` emits a record envelope.
Each feature and envelope includes source URL, LINZ publisher, CC BY 4.0 licence,
UTC retrieval time and `latest_data` (mirror edit time, not imagery capture date).
Network calls time out after 10 seconds and feature responses are capped at 8 MiB.

No result at a point means no mapped record there (for example sea or some roads), not proof of anything else.

**NZ Parcels is unavailable in the verified public mirror (22 December 2026).**
`features parcels` fails explicitly with exit code 7. Current primary parcels
are available but exclude non-primary, historic and pending parcels. Use
`layer 51571 --json` for NZ Parcels catalogue metadata. **Downloading that full layer needs your own free LINZ
account or API key** at data.linz.govt.nz. This skill never asks for or uses a key.

## Resources

- CLI: `scripts/cli.py`
- Smoke test: `scripts/smoke_test.py`
- API notes: `references/api-notes.md`

## Notes

Metadata/search is no-auth. Some download/query service URLs advertise API-key variants; the skill reports those boundaries rather than bypassing them.
