---
name: qld-tsunami-zones
description: "Look up dated Queensland, Australia tsunami evacuation map records intersecting a point or small box. Returns published zone and council names, supplier and month. Planning layer only. Cannot establish safety, current warnings, routes or evacuation instructions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Queensland Fire Department"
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
  thecolab.source_url: "https://services1.arcgis.com/vkTwD8kHw2woKBqV/arcgis/rest/services/Tsunami_LGA_AEIP_Data_V2/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com,www.arcgis.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland tsunami evacuation map records

Read dated planning records from the [Queensland Fire Department map](https://www.fire.qld.gov.au/prepare/tsunami/evacuation-areas).
QFD describes broad, conservative estimates that may be outdated. Quote
the supplied month on every match. This layer has no current warnings,
evacuation instructions or routes. A match does not establish present
danger. **No match does not establish safety.** Coverage is uncertain.

```bash
python3 skills/qld-tsunami-zones/scripts/cli.py --point 153.43 -28.002
python3 skills/qld-tsunami-zones/scripts/cli.py --bbox 146.80,-19.27,146.83,-19.24 --json
python3 skills/qld-tsunami-zones/scripts/cli.py --point 145.78 -16.92 --format geojson
```

- Supply WGS84 longitude then latitude or a west,south,east,north box up to
  0.1° on each axis. Window 137–154°E and 29–9°S. The coordinates are
  sent to ArcGIS. The server tests intersection, including boundary contact.
  A box match does not imply the whole box is mapped.
- JSON `results` contain the map ID, council, zone label, source and supply
  month. GeoJSON features include whole WGS84 polygons, potentially large,
  without clipping or simplification here.
- Show `meta.warning`, source, retrieval time and `latest_data` (layer data
  edit time in UTC). The records include April and May 2021 data. The edit
  date cannot establish how recently any zone was surveyed.
  `total` is the matched ID count and `returned` counts verified features.
  Report any `partial` result with skipped IDs and reasons. No further pages.

[QFD copyright](https://www.fire.qld.gov.au/copyright) covers QFD material
on its website under CC BY 4.0 unless otherwise stated, excluding logos and
trademarks. Attribute the State of Queensland (Queensland Fire Department)
and identify the selected fields. The [ArcGIS item](https://www.arcgis.com/home/item.html?id=c8cefa865c7849dabe1cd775e78523ae)
has no separate licence statement. Check third-party permissions for
council material. See [source notes](references/source-notes.md).
