---
name: nz-strong-motion
description: "What shaking GeoNet's strong-motion instruments actually recorded in a New Zealand earthquake, station by station: peak ground acceleration (percent g), peak ground velocity (cm/s), shaking intensity (MMI) and distance. Use for 'how hard did the ground shake in Wellington in the Kaikōura earthquake', 'what was the highest acceleration recorded at Ward or Christchurch' or 'which stations measured last week's quake'. Works for events back to at least 2010 that GeoNet has processed. Does not cover people's felt reports, volcanoes or general quake lists (use geonet-nz), modelled shaking maps (use gns-hazards-nz), building damage, or raw waveforms."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "GeoNet (GNS Science)"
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
  thecolab.source_url: "https://api.geonet.org.nz/"
  thecolab.allowed_domains: "api.geonet.org.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Recorded earthquake shaking by station

Run from this skill's folder. Every command takes `--json`.

```bash
python3 scripts/cli.py recent --limit 5
python3 scripts/cli.py event 2016p858000 --limit 10
python3 scripts/cli.py event 2016p858000 --station Wellington --json
python3 scripts/cli.py event 3468575 --bbox 172.4,-43.7,172.9,-43.4 --sort distance
python3 scripts/cli.py event 2020p666015 --station BWRS --format geojson
```

1. Find the event's GeoNet public ID. `recent` lists roughly the last month of felt quakes
   (magnitude 4 and up unless you change `--min-mag`), newest first, and says for each
   whether station measurements exist. For older quakes take the ID from the GeoNet page
   address, for example `geonet.org.nz/earthquake/2016p858000`.
2. Run `event` with that ID. Results are strongest horizontal acceleration first.

`--station` matches a station code or part of its name, which is often a suburb or a
building. `--bbox` is minLon,minLat,maxLon,maxLat and keeps stations inside the box.
`--limit` defaults to 25: `meta.matching_stations` and `meta.truncated` show what was cut.

## Reading the answer

- PGA is in **percent of gravity** (60 means 0.6 g). PGV is in **cm/s**. Horizontal and
  vertical are separate. Give the unit every time.
- `mmi` is the intensity GeoNet gives that station, not what people reported.
- `null` means the station has no value for that direction, not zero.
- No published product is an error (exit 5), not "no shaking". Small quakes
  usually have none, and some larger ones do not either.
- `quality` `deleted` means GeoNet has withdrawn the event. `automatic` and
  `preliminary` can change. `recent` leaves withdrawn events out.
- Times are given in UTC and in New Zealand time.
- Stations sit on particular ground. Do not present one station as a whole town.

## Terms

[CC BY 3.0 New Zealand](https://www.geonet.org.nz/policy): credit GeoNet and its sponsors.
Dataset DOI 10.21420/X0MD-MV58.

See `references/source-notes.md`. Tests: `scripts/test_contract.py` (offline) and
`scripts/smoke_test.py`.
