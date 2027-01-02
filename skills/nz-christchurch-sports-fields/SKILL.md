---
name: nz-christchurch-sports-fields
description: "Find council sports fields and courts in Christchurch, New Zealand by sport, park or address: football, rugby, cricket, touch, softball, tennis, netball, basketball, skate, BMX and more, with surface, level and whether each is in service. Use for 'where is there a netball court near me', 'which parks have cricket pitches' or 'is there a skate park in Sumner'. No bookings, today's ground closures, fixtures, lights or club contacts, and no indoor stadiums or school grounds."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "sport-and-recreation"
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
  thecolab.source_url: "https://gis.ccc.govt.nz/server/rest/services/OpenData/Recreation/FeatureServer/3"
  thecolab.allowed_domains: "gis.ccc.govt.nz,www.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch sports fields and courts

Fields, courts, cricket wickets, skate and BMX areas in Christchurch City Council's
parks register. Run from the repository root.

```bash
python3 skills/nz-christchurch-sports-fields/scripts/cli.py --sport netball --address "60 Cathedral Square" --radius 3000 --json
python3 skills/nz-christchurch-sports-fields/scripts/cli.py --park "Warren Park" --json
python3 skills/nz-christchurch-sports-fields/scripts/cli.py --sport cricket --park hagley --include-out-of-service --json
python3 skills/nz-christchurch-sports-fields/scripts/cli.py --sport skateboard --limit 30 --json
python3 skills/nz-christchurch-sports-fields/scripts/cli.py --sport tennis --surface astroturf --page 2 --limit 10 --json
python3 skills/nz-christchurch-sports-fields/scripts/cli.py --kind field --lat -43.5250 --lon 172.6200 --format geojson
```

- `--sport`, `--park` and `--surface` take a name or part of one. An unknown value is
  an error that lists the published ones. Soccer is `Football`, touch is `Touch
  Rugby`, a skate park is `Skateboard`.
- Place: `--address`, `--lat` with `--lon`, or `--bbox west,south,east,north`.
  `--radius` is up to 10000 metres, default 1500. Results come nearest first.
- `--kind` is `field` (marked grass fields), `court` (courts, cricket wickets, skate,
  BMX and athletics areas) or `all` (default). `Cricket` and others are in both.

## Reading the answer

- **`In Service` does not mean open today.** This is the register. It does not know
  about rain closures, bookings or games. Send people to the council for those.
- Records marked `Out of Service` are hidden and counted in `out_of_service_hidden`.
  `--include-out-of-service` lists them.
- **Do not add records up as separate grounds.** The same grass can be a rugby field
  in winter and a cricket field in summer. One record can also be several courts, as
  `description` sometimes says.
- `season_start` and `season_end` are the last dates recorded, mostly 2022 to 2024.
  They are not this season's dates.
- `left_out_no_park` names records that fit a park search but give no park. Find them
  by place.
- `by_sport` counts everything that matched, not only this page. The council spells
  asphalt `Ashphalt`, and `Unknown` means the surface was not recorded.
- `distance_m` is a straight line to the edge of the field or court.

Data: Christchurch City Council,
[Sport Field (OpenData)](https://www.arcgis.com/home/item.html?id=91034896240d428e82483440f9c21639) and
[Sport Area (OpenData)](https://www.arcgis.com/home/item.html?id=98c45300885d48aaa46b1317921fa7b5),
both [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit the council.
See [references/source-notes.md](references/source-notes.md) for fields and limits.
