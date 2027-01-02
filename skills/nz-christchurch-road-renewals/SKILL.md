---
name: nz-christchurch-road-renewals
description: "Check whether a Christchurch, New Zealand street or footpath is on the council's list for resurfacing, resealing, kerb replacement or reconstruction: which section, which financial year, planned material, and whether it is shortlisted, ready or completed. Use for 'when is my street being resealed', 'is our footpath getting fixed' or 'chip seal or asphalt'. Programme only: no exact work dates, road closures or pothole reports, and no state highways."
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
  thecolab.source_url: "https://gis.ccc.govt.nz/server/rest/services/OpenData/Road/FeatureServer/3"
  thecolab.allowed_domains: "gis.ccc.govt.nz,www.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch road renewals

Christchurch City Council's forward works programme for streets and footpaths:
resurfacing, kerb and channel, and reconstruction, section by section. Run from the
repository root.

```bash
python3 skills/nz-christchurch-road-renewals/scripts/cli.py --road "Dyers Pass Road" --json
python3 skills/nz-christchurch-road-renewals/scripts/cli.py --road "Buchanans Road" --asset footpath --year 2026/27 --json
python3 skills/nz-christchurch-road-renewals/scripts/cli.py --address "20 Augusta Street" --radius 60 --json
python3 skills/nz-christchurch-road-renewals/scripts/cli.py --planning-status "Deferred" --page 2 --json
python3 skills/nz-christchurch-road-renewals/scripts/cli.py --year 2027/28 --asset channel --limit 50 --json
python3 skills/nz-christchurch-road-renewals/scripts/cli.py --lat -43.5475 --lon 172.6360 --radius 200 --format geojson
```

- `--road` takes the road name alone. "Rd" and "Road", "Mt" and "Mount" are the
  same. A real road with nothing planned gives an empty answer, and an unknown road
  is an error that offers similar names.
- `--asset` is `road` (published as `Carriageway`), `footpath` (`Pathway`),
  `channel` (kerb and channel) or `whole-width` (`Entire Road Width`).
- `--year` is a financial year, 1 July to 30 June. `--planning-status` takes the
  published status or part of it.
- Place: `--address`, `--lat` with `--lon`, or `--bbox west,south,east,north`.
  `--radius` is up to 2000 metres, default 40. A corner house can pick up the side
  street and a short radius can miss a wide road, so check `road` in the answer.

## Reading the answer

- **Give the section and the status with every row.** One street often has several
  rows: other sections, other years, and the footpath apart from the road.
- **`Shortlist` is a candidate, not a promise.** `Deferred` means put off. `Ready To
  Deliver`, `Under Design/ Project`, `Clash detection`, `Checks Final` and `Field
  validation` are the council's own steps before the work. Quote them as they are.
  Only `Works Completed` says that the work is done, and it gives no finish date. Work
  done early keeps its planned year.
- **There is no work date.** Do not turn a financial year into a month, and do not
  infer a road closure.
- `start_m` and `end_m` are metres along the council's road line. They are not house
  numbers. Use `--address` or the map shape to see which end is meant.
- `road` is the council's own label, such as `CASHMERE RD 1 EAST HENDERSONS RD`.
- `proposed_material` is planned. Three rows have the treatment text `Treat
  Function`, a slip in the source.
- `last_edited` is when the council last changed the row, in New Zealand time.

For council building projects use `nz-christchurch-capital-projects`. For state
highways use `nz-road-closures`.

Data: [Christchurch City Council, RAMM Road Assets FWP (OpenData)](https://www.arcgis.com/home/item.html?id=c3847d641c39460486256cbcbcae3f92),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit the council.
See [references/source-notes.md](references/source-notes.md) for fields and limits.
