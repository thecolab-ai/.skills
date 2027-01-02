---
name: qld-groundwater
description: "Find Queensland, Australia government groundwater monitoring bores in a map box and look up a bore number for the latest water level records by pipe. Returns signed readings in metres, reference labels, dates and quality codes. Excludes real-time readings, private owner data, water quality and suitability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "State of Queensland"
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
  thecolab.source_url: "https://spatial-gis.information.qld.gov.au/arcgis/rest/services/InlandWaters/GroundAndSurfaceWaterMonitoring/MapServer/3"
  thecolab.allowed_domains: "spatial-gis.information.qld.gov.au, resources.information.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland groundwater

Find a registered number (RN) in Queensland's current water level monitoring
layer, then read the water level report by RN. The map excludes bores outside
this monitoring layer. The report can contain historical observations.

```sh
python3 scripts/cli.py bores --bbox 151.6,-27.8,151.9,-27.3 --json
python3 scripts/cli.py bores --bbox 151.6,-27.8,151.9,-27.3 --page 3 --format geojson
python3 scripts/cli.py levels 42230934
python3 scripts/cli.py levels 42230935 --json
```

- Give the WGS84 box as west,south,east,north in degrees. Use a small box.
  Each page has up to 20 points in object ID order. Report the total and
  follow `meta.next_page` until null when all points are needed. Each request
  reads the live map, so the set can change. GeoJSON uses longitude first.
  The layer's update time is unknown. Drilling dates describe the facility.
- Give the numeric RN without a prefix. Quote the latest recorded day **for
  each pipe** and all rows tied that day. Time is HHMM when supplied, with
  no zone stated. A local age flag marks readings over 180 days old using
  Queensland time (AEST, UTC+10 year round). Current levels are unknown.
- Keep the signs on Measurement and ElevationMeas in metres. Include the
  measuring point, measurement type and quality code as published. Null
  means a blank or N/A metre value or another missing field. The lookup does not infer a datum, depth below ground,
  water quality or suitability. If `has_remark` is true check the report
  directly for context. Collector details and free text are omitted.
- Report partial coverage and the skipped count. Skips identify a page
  position and RN, or a CSV record (first data row is 1) and pipe when
  known. All entries sharing a bore number or object ID on one page
  are withheld. Surrounding whitespace in CSV identifiers is ignored.
  An invalid date withholds the identified pipe. A damaged measurement
  never promotes an older record. Only readable ties are shown. If a
  pipe identifier is missing, the latest date cannot be guaranteed.
- Cite the source URL and UTC retrieval time. A failed or empty report
  leaves the reading unknown. The report service can reject requests with
  an HTML page, including for an unrecognised RN.

[Monitoring layer](https://spatial-gis.information.qld.gov.au/arcgis/rest/services/InlandWaters/GroundAndSurfaceWaterMonitoring/MapServer/3)
© State of Queensland (Department of Resources) 2021.
The [groundwater database catalogue](https://www.data.qld.gov.au/dataset/groundwater-database-queensland)
lists a Single Supply Licence and marks it as non-open. Check permission for
redistribution or commercial use. See the [bore reports guide](https://www.business.qld.gov.au/industries/mining-energy-water/water/bores-drilling/bore-reports)
and [source notes](references/source-notes.md).
