---
name: nz-satellite-radar
description: "Read Sentinel-1 satellite radar over a New Zealand paddock, farm block or point, through cloud and in the dark. Gives VV and VH backscatter (gamma nought, linear and dB), the VH/VV ratio, the date and the orbit, between dates and for the same weeks in earlier years. Use for radar, SAR, backscatter, or satellite readings when it has been cloudy. Not for soil moisture, pasture cover, feed, flood maps, rain radar or greenness (use nz-satellite-greenness). No Chatham Islands images."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "geospatial"
  thecolab.source_owner: "European Union Copernicus programme"
  thecolab.source_type: "mixed"
  thecolab.auth: "none"
  thecolab.access_mode: "public-STAC-and-COG-HTTPS"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://planetarycomputer.microsoft.com/api/stac/v1/collections/sentinel-1-rtc"
  thecolab.allowed_domains: "planetarycomputer.microsoft.com,sentinel1euwestrtc.blob.core.windows.net"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Satellite Radar

Reads the 10 m radar pixels inside a paddock from open Sentinel-1 image files
that are already corrected for terrain. Radar sees through cloud and at night,
so it has readings in the weeks when optical satellites have none. No key, no
GDAL.

## Commands

Run from the repository root. Give either `--lon` and `--lat` (circle, default
radius 100 m) or `--boundary` with a GeoJSON Polygon or MultiPolygon up to
1,000 ha.

```bash
python3 skills/nz-satellite-radar/scripts/cli.py latest --lon 171.75 --lat -43.9 --json
python3 skills/nz-satellite-radar/scripts/cli.py latest --boundary paddock.geojson --days 30
python3 skills/nz-satellite-radar/scripts/cli.py history --lon 171.75 --lat -43.9 --from 2026-11-20 --to 2026-12-22 --json
python3 skills/nz-satellite-radar/scripts/cli.py history --lon 175.6 --lat -37.9 --from 2026-06-01 --to 2026-12-22 --orbit 81
python3 skills/nz-satellite-radar/scripts/cli.py compare-years --lon 171.75 --lat -43.9 --to 2026-12-22 --years 2 --json
```

Each pass takes 1 to 3 seconds to read. `scripts/run_skill.py` stops a command
after 60 seconds, so run long histories and `compare-years` through
`scripts/cli.py` directly, or choose one `--orbit`.

## Reading the answer

| Field | Meaning |
|---|---|
| `vv_gamma0_linear`, `vh_gamma0_linear` | Mean backscatter as linear power, no unit |
| `vv_gamma0_db`, `vh_gamma0_db` | That mean in dB. Pixels are averaged before converting |
| `vv_median_db`, `vh_median_db` | The middle pixel in dB |
| `vh_vv_ratio_db` | VH minus VV in dB |
| `pixels`, `pixels_used`, `pixels_no_data` | Pixels in the area, averaged, and without data |
| `relative_orbit`, `orbit_direction`, `satellite` | Which view this is |

- **Compare readings only within one relative orbit and direction.** Each orbit
  looks from its own angle, so a paddock reads differently from each one on the
  same ground. `history` and `compare-years` group by orbit for this reason. Do
  not line up readings from different groups as a trend.
- **`bright_pixels_dominate`** is true when the mean is over 3 dB above the
  middle pixel. A shed, irrigator or other hard object is probably in the area.
  Say so, and quote the median too. A boundary drawn inside the fences helps.
- `acquired_at` is UTC. `nz_date` and `nz_time` are New Zealand time. Passes come
  at about 6 to 7 am and 8 to 9 pm in summer.
- `meta.status` is `ok`, `no_usable_image`, `no_images` or `partial`.
  `meta.partial` is true when any pass could not be read or used.
- `meta.refused` lists every image turned down and why. `outside_image` is
  normal: the search reaches 5 km past the area, so it also finds neighbours.
- `history` returns the newest readings first. If `truncated` is true, older
  passes were not read.
- In `compare-years`, each year averages up to `--limit` readings per orbit in
  linear power. A year marked `could_not_check` was not read: do not call it
  empty. One wet day can move a reading by over 1 dB; say how many there were.

## Limits

- **Never convert this to soil moisture, feed, cover or biomass.** Rain, wet
  soil, crop structure, grazing, cultivation and row direction all move the
  signal, and one reading cannot tell them apart.
- Radar images are grainy (speckle). Areas under about 1 ha are noisy, and
  neighbouring 10 m pixels are not independent: true detail is about 20 m.
- It has no land mask. A point in the sea or a lake gives a reading of water.
- Each orbit normally returns every 12 days. New images take about two days or
  more to appear.
- Images start on 14 March 2018 here. The archive goes back to 2014, but older
  files have false low values near their edges that nothing marks.
- The collection holds nothing east of 180 degrees, so there are no Chatham
  Islands readings (checked 23 December 2026).

## Terms

The corrected images are
[CC-BY-4.0](https://planetarycomputer.microsoft.com/api/stac/v1/collections/sentinel-1-rtc).
Show the `meta.attribution` line. The collection page says a Planetary Computer
account is needed to read these files. On 23 December 2026 the host gave
anonymous read access without one, and this skill uses only that. If the host
starts refusing, the skill reports it as blocked. Check that your use is allowed.

See [references/source-notes.md](references/source-notes.md) for the file format
and the evidence. Verify with `scripts/test_contract.py` (offline) and
`scripts/smoke_test.py` (offline plus one live check).
