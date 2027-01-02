---
name: nz-marlborough-bus-stops
description: "Find where Marlborough's public bus stops are in Blenheim, Picton, Waikawa and Spring Creek: the nearest stop to a place, every stop on the Blenheim North, Blenheim South or Picton to Blenheim route, and the mapped route lines. No departure times, timetables, fares, live buses, detours, school buses or intercity coaches. It links the council's timetable page."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "marlborough"
  thecolab.category: "transport"
  thecolab.source_owner: "Marlborough District Council"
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
  thecolab.source_url: "https://services1.arcgis.com/7lDgNNvi1loJ2Vtt/arcgis/rest/services/Bus_Stops/FeatureServer/5"
  thecolab.allowed_domains: "services1.arcgis.com,www.marlborough.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Marlborough bus stops

Stops and route lines on Marlborough District Council's map of its three public bus routes: Blenheim North (1), Blenheim South (2) and Picton to Blenheim through Spring Creek (3).

```bash
python3 scripts/cli.py stops --town Picton
python3 scripts/cli.py stops --route picton --json
python3 scripts/cli.py stops --lat -41.2885 --lon 174.007 --radius-km 0.5
python3 scripts/cli.py stops --name hospital
python3 scripts/cli.py routes --route south --format geojson
```

- `--lat` and `--lon` (WGS84) list the nearest stop first, within 1 km unless `--radius-km` says otherwise. If none is that near, a note names the nearest.
- `--route` takes north, south, picton or the route number. `--town` takes Blenheim, Picton, Waikawa or Spring Creek. An unknown value is an error that lists the valid ones.
- `stops --bbox west,south,east,north` filters mapped points locally, including the edges (WGS84 degrees).
- `routes` lists the mapped lines. Use `--format geojson` for the shapes.

## Read the answer correctly

- **There are no times here.** Give the [council's timetable page](https://www.marlborough.govt.nz/services/bus-services/bus-routes-in-marlborough) for times and running days. Never guess a time or a frequency. Say that running days need checking too, above all for Picton.
- `stop_number` is the council's number on that route. Numbers repeat between routes and have gaps, so give the stop's name. It does not prove the order of travel.
- Stop names are the council's. Some use an old shop name, such as Countdown.
- Two stops have no town recorded. A note names them when `--town` is used.
- Distances are straight lines. The map does not show which side of the road, shelters, access or temporary stop moves.
- `meta.latest_data` is when the council last reloaded the map. It is not the timetable's date.
- If `meta.partial` is true, say what is missing from `meta.notes` and `meta.skipped`.

For cash fares use `marlborough-bus-fares`. Data: [bus stops](https://www.arcgis.com/home/item.html?id=aed18cabde3d4ed18aa1592c34f78f32) and [bus routes](https://www.arcgis.com/home/item.html?id=58002bad13004b0b93274aef4f1f08ee), CC BY 4.0, credit Marlborough District Council.

[Source notes](references/source-notes.md) covers fields and checks. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for two live lookups.
