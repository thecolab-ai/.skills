---
name: nz-christchurch-bike-parking
description: "Find bike parking in Christchurch, New Zealand: council-recorded cycle stands and racks near an address or in a park, with the number of bikes each holds, design, owner and whether it is in service. Also finds Locky Dock stands and public bike repair stations. Use for 'where can I lock my bike near the library' or 'bike racks at Jellie Park'. No live availability, prices or opening hours, and no bike hire or cycleway routes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "transport"
  thecolab.source_owner: "Christchurch City Council"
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
  thecolab.source_url: "https://gis.ccc.govt.nz/server/rest/services/OpenData/Cycle/FeatureServer/0"
  thecolab.allowed_domains: "gis.ccc.govt.nz,www.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch bike parking

Cycle stands, Locky Docks and repair stations in Christchurch City Council's asset
register. Run from the repository root.

```bash
python3 skills/nz-christchurch-bike-parking/scripts/cli.py --address "60 Cathedral Square" --radius 150 --json
python3 skills/nz-christchurch-bike-parking/scripts/cli.py --site "Jellie Park" --json
python3 skills/nz-christchurch-bike-parking/scripts/cli.py --design "Locky Dock" --json
python3 skills/nz-christchurch-bike-parking/scripts/cli.py --type repair-station --json
python3 skills/nz-christchurch-bike-parking/scripts/cli.py --lat -43.5309 --lon 172.6366 --limit 50 --page 2 --json
python3 skills/nz-christchurch-bike-parking/scripts/cli.py --bbox 172.63,-43.535,172.64,-43.53 --format geojson
```

- Place is the best search: `--address`, `--lat` with `--lon`, or `--bbox
  west,south,east,north`. `--radius` is up to 5000 metres, default 300. Results come
  nearest first, with `distance_m` in a straight line.
- `--site` finds every council park or facility with those words. Two in three
  records name no site, so also search by place.
- `--design` takes a design or part of one: `Locky Dock`, `Sheffield`, `Horseshoe`.
- `--type` is `stand` (default), `repair-station` (3 in the city) or `all`.

## Reading the answer

- **`bikes` is how many bikes the stand is recorded as holding**, not the free spaces
  now. Null means not recorded, not none.
- `owner` `Private` is a stand on business or other land. The council does not say
  whether the public may use it. That covers most Locky Docks, so check access with
  the operator.
- Give `surveyed`. Many stands were last checked in 2022 or 2023, some in 2008.
- Out of service and removed stands are hidden and counted in
  `out_of_service_hidden`. `--include-out-of-service` lists them.
- `other_items_here` counts what else is recorded there, such as barriers, which are
  not parking, and `Unknown` items, which may be.
- **An empty answer does not show that there is no bike parking.** The register does
  not hold every shop or workplace.
- `position` is a council note such as `49m SE of Centre of Park`.

For mountain bike tracks use `nz-christchurch-track-access`.

Data: [Christchurch City Council, Cycle Equipment (OpenData)](https://www.arcgis.com/home/item.html?id=146e63d5509142d2aff5e8a3c643aa2a),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit the council.
See [references/source-notes.md](references/source-notes.md) for fields and limits.
