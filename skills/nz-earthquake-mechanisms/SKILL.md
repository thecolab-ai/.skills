---
name: nz-earthquake-mechanisms
description: "How the fault moved in a New Zealand earthquake: GeoNet moment tensor (focal mechanism, CMT) solutions with strike, dip and rake for both nodal planes, centroid depth, moment magnitude (Mw) and seismic moment. Find one by GeoNet public ID, date, magnitude or distance from a point, from August 2003, mostly magnitude 4 and up. For recent quake lists, shaking and felt reports use geonet-nz. No fault names, forecasts or place-name search."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "environment"
  thecolab.source_owner: "GeoNet (Earth Sciences New Zealand)"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://github.com/GeoNet/data/tree/main/moment-tensor"
  thecolab.allowed_domains: "raw.githubusercontent.com,github.com,www.geonet.org.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ earthquake mechanisms

Read [GeoNet's moment tensor solutions](https://github.com/GeoNet/data/tree/main/moment-tensor): the direction and type of
fault movement, the depth of the main energy release and the size of selected New Zealand earthquakes.

```bash
python3 skills/nz-earthquake-mechanisms/scripts/cli.py event 2016p858000
python3 skills/nz-earthquake-mechanisms/scripts/cli.py search --from 2016-11-14 --to 2016-11-14 --json
python3 skills/nz-earthquake-mechanisms/scripts/cli.py search --near 172.64,-43.53 --radius 30 --min-mw 5 --json
python3 skills/nz-earthquake-mechanisms/scripts/cli.py search --sort magnitude --limit 5
python3 skills/nz-earthquake-mechanisms/scripts/cli.py search --bbox 176,-41,179,-37 --from 2026-01-01 --format geojson
```

- `event` takes a GeoNet public ID. Get one from `geonet-nz` or the address of a GeoNet earthquake page.
- `search` filters by New Zealand date, moment magnitude, distance from a point (longitude first, km) or box. Look up a
  town's coordinates first, because the source has no place names. Newest first, 20 records unless `--limit` is given.
  Read `total` and `truncated`. East of the 180° line the longitude is negative: write `--near=-178,-30` or
  `--bbox=-179,-32,-176,-28`, with the equals sign.

## Reporting

- Give both nodal planes. The solution cannot tell which of the two is the real fault.
- Angles are in degrees. Rake says how the rock above the plane moved: near 90 up (reverse), near -90 down (normal), near
  0 left-lateral and near 180 or -180 right-lateral. Values between are a mix. Repeat the numbers with any description.
- `centroid_depth_km` is the centre of the movement. It differs from the depth on GeoNet's earthquake page, where rupture
  started.
- `moment_magnitude_mw` and `local_magnitude_ml` are different scales. Name the one you quote.
- Times are given in UTC and New Zealand time, to the minute.
- Null means the source has no value. `external_agency_solution` marks solutions from outside GeoNet.
- An empty result means no published solution. Scientists work these out by hand for some earthquakes, mostly magnitude
  4 and up. The earthquake may still have happened.
- If `partial` is true, name the rows in `skipped`.

Credit: "We acknowledge the New Zealand GeoNet project and its sponsors for providing data used here." The data is under
[Creative Commons Attribution 3.0 New Zealand](https://www.geonet.org.nz/policy), DOI 10.21420/MMJ9-CZ67.

Exit codes: 2 bad input, 4 blocked or rate limited, 5 network failure, 6 the source changed.

`scripts/source.py` reads the file and `scripts/provenance.py` builds the output. `scripts/test_contract.py` runs offline
with `scripts/offline.py`. `scripts/smoke_test.py` also checks the live file. See
[source notes](references/source-notes.md).
