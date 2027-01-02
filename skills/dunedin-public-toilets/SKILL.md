---
name: dunedin-public-toilets
description: "Find Dunedin, New Zealand public toilets by street or reserve, with seasonal hours, baby change, left or right accessible toilet flags and nearby parking. No live opening or access guarantee."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago"
  thecolab.place: "dunedin"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Dunedin City Council"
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
  thecolab.source_url: "https://apps.dunedin.govt.nz/arcgis/rest/services/Public/Recreation/FeatureServer/1"
  thecolab.allowed_domains: "apps.dunedin.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Dunedin public toilets

Search the [Dunedin City Council map layer](https://apps.dunedin.govt.nz/arcgis/rest/services/Public/Recreation/FeatureServer/1).
Use the street or description, or ask for specific facilities.

```bash
python3 scripts/cli.py --location Brighton
python3 scripts/cli.py --require right --require baby --json
python3 scripts/cli.py --bbox 170.507,-45.877,170.509,-45.875 --format geojson
```

- `--location` matches a substring of the address or location description, ignoring case and macrons. There is no separate suburb index. The same address can have several points with different hours.
- Repeat `--require` for all requested flags to be **Yes**. `left` and `right` are accessible toilets with left or right hand exchange. Other options are `baby` (baby change), `unisex`, `sanitary-bin` and `parking` (car parking close by). A blank flag is unknown. A filtered result can miss facilities where only free text describes a feature.
- Omit filters for all points. The optional WGS84 box is inclusive west,south,east,north in degrees. JSON includes geometry, GeoJSON uses a FeatureCollection. `meta.total` and `layer_total` count matching and all mapped points.
- Give location, description, flags and full hours together. Keep seasonal, installation and booking qualifiers even for a 24/7 listing. Hours are local (Pacific/Auckland). The source date, current access and closures are unknown. No matches give an error.
- Cite Dunedin City Council, `meta.source_url` and UTC `retrieved_at`. [Council website terms](https://www.dunedin.govt.nz/about-this-site) allow free use of council information with source acknowledgement. External material retains its own copyright. Link clearly to the council without framing. The map layer states no separate licence. See [source notes](references/source-notes.md).
