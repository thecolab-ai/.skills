---
name: nz-christchurch-track-access
description: "Check whether a Christchurch or Banks Peninsula, New Zealand council walking track or mountain bike track is listed as open, partially open or closed, and the warning on it: Port Hills tracks, Rapaki, Bottle Lake Forest, Okuti, Crater Rim Walkway. Also gives dog rules, bike grade, distance, walking time and wheelchair access. Christchurch City Council records only, not live weather closures, DOC tracks elsewhere or Christchurch Adventure Park."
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
  thecolab.source_url: "https://gis.ccc.govt.nz/server/rest/services/OpenData/HardSurface/FeatureServer/6"
  thecolab.allowed_domains: "gis.ccc.govt.nz,www.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch track access

The status and warnings that Christchurch City Council publishes for its walking
and mountain bike tracks. Run from the repository root.

```bash
python3 skills/nz-christchurch-track-access/scripts/cli.py --name "Okuti" --json
python3 skills/nz-christchurch-track-access/scripts/cli.py --name "Rapaki" --activity mountain-bike --json
python3 skills/nz-christchurch-track-access/scripts/cli.py --not-open --limit 50 --json
python3 skills/nz-christchurch-track-access/scripts/cli.py --area "Port Hills" --activity walk --page 2 --json
python3 skills/nz-christchurch-track-access/scripts/cli.py --lat -43.58 --lon 172.65 --radius 1500 --format geojson
```

- `--name` finds part of a track or segment name. Macrons are optional. No match
  is an empty answer with `no_match`: it says nothing about the track itself.
- `--activity` is `walk` or `mountain-bike`. Records that do not say which are
  left out, counted in `left_out_no_activity`, and the answer is marked `partial`.
- `--area` takes a council area such as "Port Hills" or "Banks Peninsula".
  45 records name no area. They are left out in the same way.
- Place: `--address` (a Christchurch street address), `--lat` with `--lon`, or
  `--bbox west,south,east,north`. `--radius` is up to 10000 metres, default 1000.

## Reading the answer

- **Walking and biking are separate records.** Give each `published_status` with
  its `activity`. A track can be closed to bikes and partly open to walkers.
- **Always read out `warning`**, also when the status is Open. The first 1.1 km of
  a "closed" track may be open.
- `closure_mentioned` appears when the status is Open but the record's own text
  mentions a closure, such as lambing. Many of these texts have no year. Report
  both, and do not decide which is right.
- **Open here is not proof that a track is open today.** This is a register that
  staff edit, not a live feed. Give `last_edited`, and send people to
  `council_page` and the signs. Never call a track safe.
- Unnamed connector tracks have a null name. Null in any field means not recorded.
- Lengths and times are the council's own text. Edit times are New Zealand time.

For DOC tracks use `doc-nz`. For the lift-served bike park use
`christchurch-adventure-park`.

Data: [Christchurch City Council, Walking and Mountain Bike Route (OpenData)](https://www.arcgis.com/home/item.html?id=866f1329087d46b4b4bd4b370aea297f),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit the council.
See [references/source-notes.md](references/source-notes.md) for fields and limits.
