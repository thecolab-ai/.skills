---
name: nz-satellite-greenness
description: "Say when a New Zealand paddock, farm block or point last had a clear Sentinel-2 satellite view, and how green it was (NDVI). Gives the greenness history between dates, and the same weeks in earlier years. Use for is my paddock greener than last year, has it browned off, last clear satellite image, NDVI. Not for pasture cover in kilograms, growth rates, feed budgets, crop type or aerial photos."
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
  thecolab.source_url: "https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a"
  thecolab.allowed_domains: "earth-search.aws.element84.com,sentinel-cogs.s3.us-west-2.amazonaws.com,sentinels.copernicus.eu"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Satellite Greenness

Reads the 10 m red and near-infrared pixels inside a paddock from the open
Sentinel-2 image files and returns NDVI, a greenness index from -1 to 1. No key,
no GDAL. Works for mainland New Zealand and the Chathams.

## Commands

Run from the repository root. Give either `--lon` and `--lat` (circle, default
radius 100 m) or `--boundary` with a GeoJSON Polygon or MultiPolygon up to
1,000 ha.

```bash
python3 skills/nz-satellite-greenness/scripts/cli.py latest --lon 171.75 --lat -43.9 --json
python3 skills/nz-satellite-greenness/scripts/cli.py latest --boundary paddock.geojson --days 60
python3 skills/nz-satellite-greenness/scripts/cli.py history --lon 171.75 --lat -43.9 --from 2026-11-01 --to 2026-12-20 --json
python3 skills/nz-satellite-greenness/scripts/cli.py compare-years --lon 175.6 --lat -40.3 --to 2026-12-14 --days 28 --years 2 --json
```

`scripts/run_skill.py` stops a command after 60 seconds, so run long histories and
`compare-years` through `scripts/cli.py` directly.

Images are read one at a time. `latest` usually takes 10 to 40 seconds. A
history or a comparison over several years can take one to four minutes, so
allow for that in any timeout.

## Reading the answer

- Report `nz_date` and `ndvi_median` together, with `clear_share`. `ndvi_p10`
  and `ndvi_p90` show how uneven the paddock is.
- `acquired_at` is UTC. The satellite passes at about 22:30 UTC, which is the
  next day in New Zealand; `nz_date` allows for that.
- **"No clear image" is a normal answer**, not a failure. `meta.status` is:

| Status | Meaning |
|---|---|
| `clear` | At least one good reading |
| `no_clear_image` | Every image was checked and none showed enough of the paddock |
| `no_usable_image` | A view was clear, but its pixel values could not be trusted |
| `no_images` | The catalogue holds none for the period |
| `partial` | None found, but some images were not checked or could not be read |

- `meta.refused` lists every image turned down and why.
- `history` returns the newest readings first. If `truncated` is true, older
  images in the period were not checked.
- In `compare-years`, `ndvi` is the median of up to `--limit` clear readings in
  that window. One reading in a year is weak evidence; say how many there were.
  A year marked `could_not_check` was not read: say so, and do not call it empty.

## Checks on each image

- **Cloud** is counted inside the paddock from the image's own class map. The
  whole-image figure is returned for context and never decides anything. At
  least 80% of the area must be clear land; change that with `--min-clear`.
- **False high readings.** An image is refused as `clamped_to_zero` when over 5%
  of the clear pixels are almost zero in red or near-infrared, and as
  `implausibly_high` when the median is above 0.95. On 14 December 2026 one such
  scene read 0.997 where the last good one read 0.869.
- **Brightness offset.** Each image's own flag is checked. Images whose flag is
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
- Images begin in 2017 and are thinner before 2019.
- Only the centre of the area is sent to the image catalogue. The boundary file
  stays on this machine.

## Terms

[Copernicus Sentinel data terms](https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice)
give free, full and open access, including adaptation and commercial use. Show
the `meta.attribution` line, "Contains modified Copernicus Sentinel data [year]".
The catalogue and files are a free third-party service with no uptime promise.

See [references/source-notes.md](references/source-notes.md) for the file format
and offset evidence. Verify with `scripts/test_contract.py` (offline) and
`scripts/smoke_test.py` (offline plus one live check).
