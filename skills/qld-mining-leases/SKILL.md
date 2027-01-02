---
name: qld-mining-leases
description: "Look up Queensland, Australia mining lease applications and grants by ML number or map area. Shows permit boundaries, minerals, area and published dates. Excludes access and surface layers, exploration permits, ownership and legal validity checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Queensland Department of Natural Resources and Mines, Manufacturing and Regional and Rural Development"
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
  thecolab.source_url: "https://spatial-gis.information.qld.gov.au/arcgis/rest/services/Economy/MinesPermitsCurrent/MapServer"
  thecolab.allowed_domains: "spatial-gis.information.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland mining lease permits

Query [Queensland's current mines permit service](https://spatial-gis.information.qld.gov.au/arcgis/rest/services/Economy/MinesPermitsCurrent/MapServer) with Python 3.

```bash
python3 skills/qld-mining-leases/scripts/cli.py --ml 8058
python3 skills/qld-mining-leases/scripts/cli.py --bbox 139.4,-20.8,139.5,-20.7 --json
python3 skills/qld-mining-leases/scripts/cli.py --ml 100336 --format geojson
```

- Supply an exact ML number, a WGS84 box (`--bbox minLon,minLat,maxLon,maxLat`) or both. For negative first coordinates use the equals form, e.g. `--bbox=-1,-20,1,-19`. The service tests intersection. Results contain full permit areas in hectares and full polygons, without clipping. Narrow queries over 200 polygons.
- Quote the ML number, application or grant status, permit state and raw mineral codes. A blank mineral field is unknown. Show lodgement, approval and expiry dates where supplied. Flag passed dates and partial results. The source provides no layer update timestamp. Give the service URL and UTC retrieval time.
- The permit polygons exclude separate surface and access layers. No match cannot establish an absence of rights. Report mapped records only. Avoid conclusions about legal validity, access or ownership. See [field and coverage notes](references/source-notes.md).

© State of Queensland (Department of Natural Resources and Mines, Manufacturing and Regional and Rural Development) 2026.
[Mining leases – Queensland](https://qldspatial.information.qld.gov.au/catalogueadmin/catalog/search/resource/details.page?uuid=%7BB0744361-423A-45EB-96BC-7AEAD3CD4E50%7D)
is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Updated data is available from the [Queensland Spatial Catalogue](https://qldspatial.information.qld.gov.au/catalogue/).
The state disclaims guarantees including accuracy and currency. Fields are selected and dates reformatted. Fixture boundaries are shortened for testing.
