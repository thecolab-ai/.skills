---
name: nz-satellite-greenness
description: "Say when a New Zealand paddock, farm block or point last had a clear Sentinel-2 or Landsat 8/9 satellite view, and how green it was (NDVI). Gives the greenness history between dates, and the same weeks in earlier years. Use for is my paddock greener than last year, has it browned off, last clear satellite image, NDVI. Not for pasture cover in kilograms, growth rates, feed budgets, crop type or aerial photos."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "European Union Copernicus programme; NASA"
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
  thecolab.source_url: "https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a"
  thecolab.allowed_domains: "earth-search.aws.element84.com,sentinel-cogs.s3.us-west-2.amazonaws.com,planetarycomputer.microsoft.com,hls2euwest.blob.core.windows.net,cmr.earthdata.nasa.gov,sentinels.copernicus.eu,www.earthdata.nasa.gov,doi.org"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Satellite Greenness

Reads the red and near-infrared pixels inside a paddock from open Sentinel-2
(10 m) and Landsat 8/9 (30 m) image files and returns NDVI, a greenness index
from -1 to 1. No key, no GDAL. Works for mainland New Zealand and the Chathams.

## Commands

Run from the repository root. Give either `--lon` and `--lat` (circle, default
radius 100 m) or `--boundary` with a GeoJSON Polygon or MultiPolygon up to
1,000 ha.

```bash
python3 skills/nz-satellite-greenness/scripts/cli.py latest --lon 171.75 --lat -43.9 --source all --json
python3 skills/nz-satellite-greenness/scripts/cli.py latest --boundary paddock.geojson --days 60
python3 skills/nz-satellite-greenness/scripts/cli.py history --lon 171.75 --lat -43.9 --from 2026-11-01 --to 2026-12-20 --json
python3 skills/nz-satellite-greenness/scripts/cli.py compare-years --lon 175.6 --lat -40.3 --to 2026-12-14 --days 28 --years 2 --json
```

## Choosing the satellite

| `--source` | Reads | Use it for |
|---|---|---|
| `sentinel-2` (default) | 10 m pixels, images from 2017 | small paddocks, detail |
| `landsat` | Landsat 8 and 9, 30 m pixels, images from 2020 | paddocks of about 2 ha or more |
| `all` | both | "when was it last seen", and weeks when Sentinel-2 was clouded out |

- For the last clear view, use `--source all`. Without it only Sentinel-2 is
  checked, so that existing commands keep giving the same readings.
- Always say which satellite and pixel size a reading came from (`satellite`,
  `pixel_size_m`). The two are measured differently: do not read a small step
  from one to the other as a change in the paddock.
- `compare-years --source all` gives each satellite its own rows, marked
  `source`, and compares it only with itself.
- Landsat needs at least 10 pixels lying wholly inside the area. A smaller or
  narrow paddock is refused with `landsat`; with `all` it is answered from
  Sentinel-2 and `meta.sources_skipped` says why.
- With `all`, if one source is down the other still answers. `meta.warning` and
  `meta.sources_not_searched` (`meta.partial` in `compare-years`) say so.

## Missing Landsat passes

Landsat images are read from Microsoft's copy of NASA's set, and that copy has
holes: over some places it lacks most passes of March 2026. So with `landsat` or
`all`, every search is compared with NASA's own public index (CMR), which lists
images but does not hand them out without a login.

- `meta.passes_not_held` (per year in `compare-years`) names each pass that NASA
  lists and Microsoft lacks: `nz_date`, `satellite`, `reason`. **They were not
  checked.** Tell the user the dates. A cloud figure beside one is for the whole
  image, not the paddock.
- `latest` names only those newer than its reading. If there are any, say that
  a newer pass exists that could not be read; do not call the reading the last view.

| `reason` | Meaning |
|---|---|
| `not_in_microsoft_copy` | NASA lists the pass, Microsoft does not hold it |
| `not_available_yet` | The same, but the pass is under 14 days old: normal delivery can explain it |
| `map_tile_not_in_microsoft_copy` | The tile that was held shows only part of the area, and a further one is absent |

- `meta.pass_index.status` is `none_missing`, `passes_missing` or
  `could_not_check`. With the last, the readings are good but nobody knows whether
  passes are missing: say so. Any `retry_after` is given.
- A pass from the last few days may not be in NASA's index yet either.
- Sentinel-2 comes from another host, and its list is not compared with an index.

`scripts/run_skill.py` stops a command after 60 seconds, so run long histories and
`compare-years` through `scripts/cli.py` directly. `--max-images` counts the
images of both satellites together, except in `compare-years`.

Images are read one at a time. `latest` usually takes 10 to 40 seconds. A
history or a comparison over several years can take one to four minutes, so
allow for that in any timeout.

## Reading the answer

- Report `nz_date` and `ndvi_median` together, with `clear_share`. `ndvi_p10`
  and `ndvi_p90` show how uneven the paddock is.
- `acquired_at` is UTC. The satellites pass at about 21:30 to 22:30 UTC, which is the
  next day in New Zealand; `nz_date` allows for that.
- **"No clear image" is a normal answer**, not a failure. `meta.status` is:

| Status | Meaning |
|---|---|
| `clear` | At least one good reading. With Landsat, also that no listed pass was left out |
| `no_clear_image` | Every image found was checked and none showed enough of the paddock. With Landsat, also that NASA lists no other pass |
| `no_usable_image` | A view was clear, but its pixel values could not be trusted |
| `no_images` | The catalogue holds none for the period. With Landsat, NASA lists none either |
| `partial` | Some passes were missing, not checked or could not be read. With Landsat there may still be readings, and they are good |

- With `landsat` or `all`, `meta.partial` is true whenever a pass may be missing.
- `meta.refused` lists every image turned down and why.
- `history` returns the newest readings first. If `truncated` is true, older
  images in the period were not checked.
- In `compare-years`, `ndvi` is the median of up to `--limit` clear readings in
  that window. One reading in a year is weak evidence; say how many there were.
  A year marked `could_not_check` was not read: say so, and do not call it empty.

## Checks on each image

- `pixels` is how many pixels the area holds, `pixels_masked` how many were not
  clear land, and `pixels_used` how many made the reading.
- **Cloud** is counted inside the paddock from the image's own class map.
  For Landsat, pixels next to cloud are left out as well. The
  whole-image figure is returned for context and never decides anything. At
  least 80% of the area must be clear land; change that with `--min-clear`.
- **False high readings.** An image is refused as `clamped_to_zero` when over 5%
  of the clear pixels are almost zero in red or near-infrared, and as
  `implausibly_high` when the median is above 0.95. On 14 December 2026 one such
  scene read 0.997 where the last good one read 0.869.
- **Haze flag (Landsat).** `high_aerosol_share` is the share of used pixels that
  NASA flags as high aerosol. In New Zealand the flag mostly marks bare or dry
  ground, so it is reported and not masked. A high share over green ground can
  be real haze: say so.
- **Brightness offset (Sentinel-2).** Each image's own flag is checked. Images whose flag is
  missing or known to be unreliable are refused as `offset_unknown`. That
  removes many images from January to March 2025.

## Limits

- **Never convert greenness to kilograms of feed**, cover or growth. No open
  New Zealand calibration exists.
- NDVI flattens out on dense pasture. It drops after grazing, mowing or
  cultivation, so browner does not mean drier.
- It cannot tell pasture from crop, weeds or trees. Edge pixels can include
  hedges, tracks and the neighbour.
- The class map can miss thin haze. Treat one odd reading with care.
- Sentinel-2 images begin in 2017 and are thinner before 2019. Landsat begins in
  2020, with fewer images until Landsat 9 joined in 2022.
- Only the centre of the area is sent to the image catalogues and NASA's index. The boundary file
  stays on this machine.

## Terms

[Copernicus Sentinel data terms](https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice)
give free, full and open access, including adaptation and commercial use. Show
the `meta.attribution` line, "Contains modified Copernicus Sentinel data [year]".

Landsat readings come from NASA's HLS set.
[NASA's data policy](https://www.earthdata.nasa.gov/learn/use-data/data-use-policy)
allows free and open use and asks for a citation, which `meta.attribution` gives.

The catalogues and files are free third-party services with no uptime promise.

See [references/source-notes.md](references/source-notes.md) for the file format
and offset evidence. Verify with `scripts/test_contract.py` (offline) and
`scripts/smoke_test.py` (offline plus one live check).
