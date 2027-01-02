---
name: nz-christchurch-water-shutoffs
description: "Check whether Christchurch City Council has turned the water off, or plans to, at a Christchurch, New Zealand address or suburb: planned and unplanned water shutoffs with start, expected finish, properties affected and job status. Use for \"why is my water off\", \"no water in Woolston\" or \"water outage on my street\". Christchurch and Banks Peninsula only. Does not confirm that water is back on, and has no boil water notices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "energy-water-and-telecoms"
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
  thecolab.source_url: "https://gis.ccc.govt.nz/server/rest/services/OpenData/WaterSupply/FeatureServer/3"
  thecolab.allowed_domains: "gis.ccc.govt.nz,www.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch water shutoffs

Water shutoffs that Christchurch City Council lists: planned work and unplanned
(`Reactive`) jobs. Run from the repository root.

```bash
python3 skills/nz-christchurch-water-shutoffs/scripts/cli.py --address "25 Greenpark Street, Hoon Hay" --json
python3 skills/nz-christchurch-water-shutoffs/scripts/cli.py --suburb "Riccarton" --json
python3 skills/nz-christchurch-water-shutoffs/scripts/cli.py --when now --json
python3 skills/nz-christchurch-water-shutoffs/scripts/cli.py --when later --limit 50 --json
python3 skills/nz-christchurch-water-shutoffs/scripts/cli.py --id 17403 --json
python3 skills/nz-christchurch-water-shutoffs/scripts/cli.py --lat -43.535 --lon 172.592 --radius 500 --format geojson
```

- `--address` is best for "my place". `distance_m` 0 means that the point is inside
  the area on the council's map. `--radius` is up to 5000 metres, default 100.
  `--lat` with `--lon`, or `--bbox west,south,east,north`, also work.
- `--suburb` takes the exact council name. "Riccarton" leaves out "Upper
  Riccarton". A known suburb with no shutoff gives an empty answer, and an unknown
  suburb is an error that lists the names.
- `--when` is `now`, `later` or `past`, judged only from the published times.
- Cancelled and withdrawn jobs are hidden and counted in
  `cancelled_or_withdrawn_hidden`. Use `--include-cancelled` to see them.

## Reading the answer

- **`timing` compares the clock with the published times. It is not the state of
  the pipes.** Many finished jobs stay on the list as `Pending` or `Started`, and
  `actual_finish` is almost always null. For a `past` job say "the published finish
  was 7 pm, and the council has not recorded whether it is back on".
- **An empty answer does not show that the water is on.** A new fault may not be
  listed yet. Tell people to phone the council.
- Keep the three statuses apart. `request_status` may be `Awaiting Approval`, so
  that job may not go ahead. `work_status` is `Pending` or `Started`.
- `actual_start` is set for unplanned jobs and `planned_start` for planned ones.
  All times are New Zealand time, with the offset.
- The area shows properties expected to be affected. `properties_affected` is the
  council's count, and 0 can mean that nobody has counted.
- A `STALE` warning means that no job has been edited for four days.

For Wellington region outages use `tiakiwai-water-nz`.

Data: [Christchurch City Council, Water Shut Off (OpenData)](https://www.arcgis.com/home/item.html?id=a61b72a1542e45fa9bdb678defa2d21d),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit the council.
See [references/source-notes.md](references/source-notes.md) for fields and limits.
