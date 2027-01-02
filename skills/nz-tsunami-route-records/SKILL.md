---
name: nz-tsunami-route-records
description: "Look up council map records of tsunami evacuation routes in Christchurch and Gisborne, New Zealand: which roads the council has recorded as a route, for vehicles or on foot, with the record's age and line on the map. Use for 'is Awapuni Road a tsunami evacuation route' or 'which routes does Christchurch list for Sumner'. Records only: no warnings, directions, safe places or advice on which way to go. For evacuation zones use nz-hazard-layers."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury,gisborne"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Christchurch City Council and Gisborne District Council"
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
  thecolab.source_url: "https://gis.ccc.govt.nz/server/rest/services/OpenData/Road/FeatureServer/4"
  thecolab.allowed_domains: "gis.ccc.govt.nz,services7.arcgis.com,www.arcgis.com,www.civildefence.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ tsunami route records

The tsunami evacuation routes that Christchurch City Council and Gisborne District
Council have recorded on their maps. Run from the repository root.

**In an emergency do not use this.** For a warning or a strong quake send people to
<https://www.civildefence.govt.nz/>. These are map records that can be years old.

```bash
python3 skills/nz-tsunami-route-records/scripts/cli.py --council gisborne --name "Awapuni Road" --json
python3 skills/nz-tsunami-route-records/scripts/cli.py --council christchurch --name "Sumner" --json
python3 skills/nz-tsunami-route-records/scripts/cli.py --council christchurch --json
python3 skills/nz-tsunami-route-records/scripts/cli.py --council gisborne --type foot --json
python3 skills/nz-tsunami-route-records/scripts/cli.py --council christchurch --address "50 Esplanade, Sumner" --radius 1000 --json
python3 skills/nz-tsunami-route-records/scripts/cli.py --council gisborne --lat -38.6700 --lon 178.0250 --radius 3000 --page 2 --format geojson
```

- `--council` is required: `christchurch` or `gisborne`. No other council here.
- `--name` finds a road anywhere in the record. In Christchurch it also finds the
  area, such as "Southshore". "Rd" and "Road" are the same.
- `--type` is `vehicle`, `foot` or `alternate`, for Gisborne only.
- Place: `--lat` with `--lon`, `--bbox west,south,east,north`, or in Christchurch
  `--address`. `--radius` is up to 5000 metres, default 500.

## Reading the answer

- **Do not give directions, choose a route or name a safe place from this.** The
  nearest line is only the nearest line. The data does not say which way to go or
  where to stop.
- **Christchurch's 14 records were last edited in December 2020**, and the answer
  carries a `STALE` warning. Say how old the record is.
- **No match does not mean safe**, and does not mean outside a tsunami zone. For
  zones use `nz-hazard-layers`.
- Christchurch gives `area` and the `roads` in order as published, such as `Bridge
  Street - Breezes Road`. It gives no route type, so that is null.
- Gisborne gives one road per line and a `route_type`. 21 of its lines have no road
  name. A name search counts them in `unnamed_lines`.
- One route can be many lines. Do not call the number of records the number of
  routes.
- Gisborne's `latest_data` is the last edit of the whole layer. It does not show when
  any one route was checked. Times are New Zealand time.

Data, both [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), credit the
council used:
[Christchurch City Council, Tsunami Evacuation Route (OpenData)](https://www.arcgis.com/home/item.html?id=495a196120b548938cd3b11ba940a33d),
[Gisborne District Council, Tsunami Evacuation Route](https://www.arcgis.com/home/item.html?id=8ee08e54d25b4a11a438a2f5fea87754).
See [references/source-notes.md](references/source-notes.md) for fields and limits.
