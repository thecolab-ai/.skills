---
name: nsw-land-zoning
description: "Look up New South Wales land zoning in Australia at a point or in a small box. Returns mapped zone codes, classes, instruments and dates. No parcel search, permitted use decision or approval check."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "NSW Department of Planning, Housing and Infrastructure"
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
  thecolab.source_url: "https://mapprod3.environment.nsw.gov.au/arcgis/rest/services/Planning/EPI_Primary_Planning_Layers/MapServer/2"
  thecolab.allowed_domains: "mapprod3.environment.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW land zoning

Look up mapped zones and environmental planning instruments (EPIs).
This covers the [Land Zoning layer](https://mapprod3.environment.nsw.gov.au/arcgis/rest/services/Planning/EPI_Primary_Planning_Layers/MapServer/2)
only. It cannot establish current planning status or permitted uses.
Separate controls, overlays, address search and parcel boundaries are
outside coverage.

Use WGS84 decimal degrees with longitude first. The map receives the
coordinates. Use a public place or a location the user intends to share.
Run in this skill directory.

```bash
python3 scripts/cli.py --point 151.774 -32.927 --json
python3 scripts/cli.py --bbox 151.17795,-33.88805,151.17805,-33.88795 --format geojson
```

The service checks intersection upstream. A box takes west, south, east
and north. Include all matches even when the point touches a boundary.
GeoJSON returns entire polygons. The CLI rejects over 50 matches or
responses over 8 MB. An empty intersection is checked with one more request
for the service's own count. A count of zero exits 0 with no results and
leaves zoning unknown. Anything else exits 6.

Report `SYM_CODE`, `LAY_CLASS`, `PURPOSE`, `EPI_NAME`, amendment and council
with each currency date. A null value means unknown. Blank council names
(`LGA_NAME`) are returned as null. Keep publication,
commencement and currency dates distinct. Dates with the `_UTC` suffix
are the original Unix millisecond fields rendered as UTC calendar dates.
Flag currency dates over 365 days old. Include the layer URL and UTC
retrieval time. `meta.latest_data` is the newest matching currency date,
and `meta.total` counts polygons.

Credit NSW Department of Planning, Housing and Infrastructure,
[Environmental Planning Instrument – Land Zoning](https://data.nsw.gov.au/data/dataset/environment-planning-instrument-local-environmental-plan-land-zoning),
Creative Commons Attribution (version unspecified). Data is spatially
filtered with formatted dates added. See [source notes](references/source-notes.md).
