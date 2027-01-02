---
name: nz-park-bbqs
description: "Find public barbecues and picnic tables in Christchurch and Queenstown Lakes, New Zealand parks: which parks have a BBQ, whether it is gas, electric or a wood fire, coin operated, sheltered, and how many picnic tables the park has. Use for 'where can we BBQ in Christchurch', 'does Avon Park have a barbecue' or 'electric BBQ near Lake Wanaka'. From council asset records. No bookings, fire bans, live faults or other councils."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury,otago"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Christchurch City Council and Queenstown Lakes District Council"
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
  thecolab.source_url: "https://gis.ccc.govt.nz/server/rest/services/OpenData/Furniture/FeatureServer/3"
  thecolab.allowed_domains: "gis.ccc.govt.nz,services1.arcgis.com,www.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ park barbecues and picnic tables

Public barbecues and picnic tables recorded by Christchurch City Council and
Queenstown Lakes District Council. Run from the repository root.

```bash
python3 skills/nz-park-bbqs/scripts/cli.py --council christchurch --park "Avon Park" --json
python3 skills/nz-park-bbqs/scripts/cli.py --council christchurch --fuel electric --json
python3 skills/nz-park-bbqs/scripts/cli.py --council queenstown-lakes --json
python3 skills/nz-park-bbqs/scripts/cli.py --council queenstown-lakes --lat -44.6950 --lon 169.1350 --radius 5000 --json
python3 skills/nz-park-bbqs/scripts/cli.py --council christchurch --show table --park "Halswell Quarry" --page 2 --json
python3 skills/nz-park-bbqs/scripts/cli.py --council christchurch --address "60 Cathedral Square" --radius 5000 --format geojson
```

- `--council` is required: `christchurch` or `queenstown-lakes` (Queenstown, Wānaka,
  Hāwea, Glenorchy, Kingston and Arrowtown).
- `--show table` lists picnic tables instead of barbecues.
- `--park` is a park name or part of one. An unknown name is an error, and does not
  show that the park has no barbecue.
- `--fuel` is `electric`, `gas` or `wood` (open fire or solid fuel).
- Place: `--lat` with `--lon`, `--bbox west,south,east,north`, or in Christchurch
  `--address`. `--radius` is up to 20000 metres, default 1500. Nearest come first.

## Reading the answer

- **`In Service`, `In Use` and `On` are asset records, not a check that it works
  today.** Give the date with the answer: `surveyed` in Christchurch, `last_edited`
  in Queenstown Lakes. Some Christchurch surveys are from 2008.
- `picnic_tables_in_park` counts the tables in use under the same park name. Null
  means the park or count could not be verified, including when table records are incomplete.
- `coin_operated` and `shelter` are published by Christchurch only. **Null does not
  mean free or unsheltered.**
- `fuel` is as published. `Unknown`, `Not Applicable` or null means it is not
  recorded, and `fuel_not_recorded` counts those that a `--fuel` search left out.
  `position` sometimes says more, such as `Double electric BBQ`.
- For a wood fire also check fire restrictions: use `nz-fire-season`. This skill
  knows nothing about permits, bookings or alcohol bans.
- An empty answer means that the register has none there. New or private ones can be
  missing.

Data, both [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Christchurch City Council:
[Barbecue (OpenData)](https://www.arcgis.com/home/item.html?id=2b3e3159b04d4fa1b483c9da86966677),
[Picnic Table (OpenData)](https://www.arcgis.com/home/item.html?id=34d4d5cd332f471288c02b09fe838be9).
[Queenstown Lakes](https://www.arcgis.com/home/item.html?id=ee6454c046504704a2cd64706850416b):
"Contains data sourced from Queenstown Lakes District Council, licensed under CC BY 4.0."
See [references/source-notes.md](references/source-notes.md) for fields and limits.
