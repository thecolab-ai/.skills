---
name: qld-petroleum-wells
description: "Find Queensland, Australia coal seam gas (CSG) and petroleum wells by well ID or map box. Shows recorded status, drilling result, well depth, operator and rig release date, including proposed wells. Excludes water bore records and production volumes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "energy-water-and-telecoms"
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
  thecolab.source_url: "https://spatial-gis.information.qld.gov.au/arcgis/rest/services/GeoscientificInformation/Boreholes/MapServer"
  thecolab.allowed_domains: "spatial-gis.information.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland petroleum and coal seam gas wells

Query the [Queensland borehole map](https://spatial-gis.information.qld.gov.au/arcgis/rest/services/GeoscientificInformation/Boreholes/MapServer) with Python 3.

```bash
python3 skills/qld-petroleum-wells/scripts/cli.py --well 1503
python3 skills/qld-petroleum-wells/scripts/cli.py --well 1 --json
python3 skills/qld-petroleum-wells/scripts/cli.py --bbox 148,-21.9,148.1,-21.8 --format geojson
```

- Supply an exact well number (optional BH prefix), a WGS84 box (`--bbox minLon,minLat,maxLon,maxLat`) or both. The service tests point intersection. Narrow areas with more than 200 wells.
- Give well ID, name, mapped status and result separately. Quote driller and logger total depths in metres and the rig release date in AEST (UTC+10) where available. Treat nulls as unknown and flag partial coverage.
- The map includes proposals and historical records. A gas result alone does not establish current production. Locations are approximate. Give the service URL and UTC retrieval time. The nightly service exposes no layer update timestamp. See [source notes](references/source-notes.md).

© State of Queensland (Department of Natural Resources and Mines, Manufacturing and Regional and Rural Development) 2026.
The [service terms](https://spatial-gis.information.qld.gov.au/arcgis/rest/services/GeoscientificInformation/Boreholes/MapServer/info/iteminfo?f=json)
specify [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Fields selected, dates reformatted and geometry requested in WGS84.
