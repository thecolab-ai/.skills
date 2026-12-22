# LINZ public STAC source notes

Authentication: none

Last verified: 2026-12-22

Primary catalogues:

- [Elevation catalogue](https://nz-elevation.s3.ap-southeast-2.amazonaws.com/catalog.json)
- [Imagery catalogue](https://nz-imagery.s3.ap-southeast-2.amazonaws.com/catalog.json)
- [Coastal catalogue](https://nz-coastal.s3.ap-southeast-2.amazonaws.com/catalog.json)
- [LINZ imagery project](https://github.com/linz/imagery) documents the public archive.

Hosts: `nz-elevation.s3.ap-southeast-2.amazonaws.com`,
`nz-imagery.s3.ap-southeast-2.amazonaws.com`,
`nz-coastal.s3.ap-southeast-2.amazonaws.com`.

Elevation and imagery selectors below were checked on 2026-10-08. The coastal
collection was checked on 2026-10-12. `latest_data` keeps the published STAC
interval end, including its UTC `Z` timestamp. Do not rewrite that timestamp
into a New Zealand civil date.

These static STAC documents have relative links: catalogue `rel=child` points
to a collection; collection `rel=item` points to tile Features. Resolve every
link and asset against its containing document URL. There is no STAC API
`/search` endpoint here. No bucket listing, credentials or signed URLs are used.

## Search method

LINZ publishes the Topo50 sheet/subtile naming algorithm in
[tile_index.py](https://github.com/linz/topo-imagery/blob/master/packages/geoprocessor-gdal/src/geoprocessor_gdal/tile/tile_index.py).
The helper independently implements the grid constants: 24,000 × 36,000 m
sheets, column-zero west origin 988,000 m, northern row AS at 6,234,000 m,
and omitted rows BI, BO, CI. Subtile names contain scale then one-based row and
column, e.g. `BA31_10000_0505` and `BA31_1000_4344`. Scale 500 uses three digits
per row/column. This is a metadata prefilter, not a geodetic transformation API.

A GRS80 transverse Mercator series projects the requested WGS84 bbox edges
into NZTM2000, with 100 m padding. Item links are filtered locally by their
published tile names, avoiding thousands of HTTP calls. Retrieved STAC polygon
or multipolygon footprints are then intersected with the original bbox,
including polygon holes. No footprints or raster URLs are guessed.

Tile Features supply `id`, `bbox`, `geometry`, `properties.start_datetime` /
`end_datetime`, and `assets.visual.href`. A COG asset must explicitly declare
`profile=cloud-optimized` in its media type. Collection metadata supplies
`license`, `providers`, `gsd`, `extent`, `linz:region`, `created` and `updated`.
Some collections omit `gsd`; resolution then comes from the published path.
Use the capture interval for `latest_data`, not processing timestamps.
The required Auckland collections declare `CC-BY-4.0`. Attribution should also
retain the collection's producer/licensor providers when publishing derivatives.

## Auckland selectors

Prefix each path with `elevation:` or `imagery:` as appropriate.

| Bucket | Path | Product |
|---|---|---|
| elevation | `auckland/auckland-part-1_2024/dem_1m/2193` | 2024 1 m DEM |
| elevation | `auckland/auckland-part-1_2024/dsm_1m/2193` | 2024 1 m DSM |
| elevation | `auckland/auckland-part-2_2024/dem_1m/2193` | 2024 1 m DEM |
| elevation | `auckland/auckland-part-2_2024/dsm_1m/2193` | 2024 1 m DSM |
| elevation | `auckland/auckland-north_2016-2018/dem_1m/2193` | 2016–18 1 m DEM |
| imagery | `auckland/auckland_2024_0.075m/rgb/2193` | 2024–25 7.5 cm RGB |
| imagery | `auckland/auckland_2024_0.075m/rgbnir/2193` | 2024–25 7.5 cm infrared |

The imagery paths say 2024, while their titles and capture intervals cover
2024–2025. Preserve that distinction. Part 1 and Part 2 elevation cover
different acquisition areas; query the relevant collection rather than merging
them into an assumed single dataset. The example bbox surrounds Mt Albert:
`174.715,-36.905,174.725,-36.895`.

## Paired aerial survey coverage

The Cathedral Square example in Christchurch uses two public LINZ RGB
surveys. Discover the selectors with `collections --kind imagery --region
canterbury` and inspect their published metadata with `info`.

```bash
python3 skills/nz-stac/scripts/cli.py pairs imagery:canterbury/christchurch_2015-2016_0.075m/rgb/2193 imagery:canterbury/christchurch_2023_0.075m/rgb/2193 --bbox 172.6363,-43.5318,172.6373,-43.5310 --json
```

- Supply two explicit imagery selectors or canonical `collection.json` HTTPS
  URLs. Supported collections are aerial photos or imagery according to the
  published title and use mainland NZ Topo50 tiles in EPSG:2193 with RGB or
  RGB-NIR products. The bbox must have positive width and height and span at
  most 0.02° per axis. The command inspects up to 12 item JSON files per survey.
- Each result gives the shared area of two published tile footprints clipped
  to the query bbox in WGS84. It supports single-ring, strictly convex
  polygons with 3–16 vertices and excludes edge contact and areas at or below
  10⁻¹⁴ square degrees. Other footprints fail explicitly. Use
  `--format geojson` to map the shared polygons.
- Capture windows must be strictly disjoint. `capture.basis=item` uses the
  Item's published instant or range, which may repeat the survey's dates.
  `capture.basis=survey` uses a single closed Collection interval when the
  Item provides no capture fields. Title years, creation, processing and
  update timestamps never serve as capture evidence.
- `meta.matched` counts all qualifying pairs before the output limit (default
  20, maximum 50). `meta.truncated` flags a result cap. The metadata also
  counts common-footprint pairs excluded for missing or overlapping dates.
  An empty result applies to the two requested surveys and bbox. Access,
  malformed metadata and exceeded candidate limits return errors.
- Each tile includes the LINZ publisher, Item and Collection source URLs,
  capture window, nominal resolution, published licence, and collection
  providers. Use the actual survey licensor and applicable attribution
  before reusing data. The command retrieves JSON only. The published
  footprint can include nodata and cannot establish pixel equivalence, exact
  registration, image quality, change, or permission to republish.
  [LINZ aerial imagery attribution guidance](https://www.linz.govt.nz/products-services/data/licensing-and-using-data/attributing-elevation-or-aerial-imagery-data)

The example returned one pair, `BX24_500_028028` in each survey. The Item
windows were 2016-01-21 to 2016-02-19 UTC and 2023-01-15 to 2023-04-04 UTC.
Both Collections declare 0.075 m RGB and CC-BY-4.0. Their respective licensors
are Christchurch City Council and Environment Canterbury.

### Dunedin Railway Station: check more than the first pair

The Christchurch selectors above return no pairs for the station bbox. Use the
local 2013 and 2018–19 Dunedin surveys for a positive control on the same bbox:

```bash
python3 skills/nz-stac/scripts/cli.py pairs \
  imagery:otago/dunedin_2013_0.125m/rgb/2193 \
  imagery:otago/dunedin_2018-2019_0.1m/rgb/2193 \
  --bbox 170.5072,-45.8756,170.5090,-45.8746 --limit 5 --json
```

This returns two pairs, one each for `CE17_1000_3022` and `CE17_1000_3023`.
With `--limit 1`, `meta.matched` is still 2 and `meta.truncated` is `true`.
The returned western footprint misses the centre of the station bbox; the
omitted eastern footprint contains it. Check `meta.truncated` before
combining the relevant shared footprints. For a point check, test against all
of them before concluding the point is outside coverage.

## Coastal selector

Prefix the path with `coastal:`. On 2026-10-12 the root catalogue returned 108
child links. `collections` pages that list (default 100, cap 200). This skill
does not publish the other children as separate catalogue rows.

| Bucket | Path | Product |
|---|---|---|
| coastal | `auckland/mangawhai-to-snells_2025/dem_1m/2193` | 2025 1 m DEM |

The collection document states `license` `CC-BY-4.0`, `gsd` 1, region
`auckland`, and temporal interval `2025-03-06T11:00:00Z` to
`2025-03-15T11:00:00Z`. Providers name Toitū Te Whenua Land Information New
Zealand as host, licensor and processor, and Woolpert as producer. Item
`AY31_10000_0103` declares asset `visual` as
`image/tiff; application=geotiff; profile=cloud-optimized`. A small bbox that
selects that tile is `174.59,-36.01,174.60,-36.00`. Read the licence from each
collection at `info` time. A catalogue title is not a licence.

Paths containing `/dem_` or `/dsm_` are labelled DEM or DSM. Published
hillshade paths such as `dem-hillshade` do not match those segments and stay
`unknown`. Do not relabel them.

`point` remains limited to `elevation` DEM and DSM collections. Coastal use
stops at tile metadata and COG hrefs. There is no raster download, bucket
mirror, or GDAL invocation. A smoke probe may request the first 16 bytes of one
COG and must not treat the raster body as a result.

OpenAerialMap and Copernicus GFM are not this bucket. GFM collection metadata
is proprietary. Neither host is allowlisted. This bucket is also not the
OpenTopography point-cloud catalogue.

## Sampling and limits

`point` provides `gdallocationinfo -valonly -wgs84 /vsicurl/<COG URL> <lon> <lat>`.
GDAL must be installed separately. The skill does not invoke GDAL, install
packages, or decode TIFF compression, floating-point predictors, georeferencing
and nodata in stdlib. Its scalar `elevation` stays null; tile availability alone
cannot establish an elevation value. The GDAL command samples band 1. DSM is
surface height, so select DEM for terrain analysis. Verify the source's vertical
datum and units rather than assuming sea-level equivalence.

Each network request has a 10 s timeout and each JSON response a 16 MiB cap.
There is no persistent cache or raster download command. Unknown tile names,
non-NZTM collections, malformed STAC and oversized bboxes fail explicitly.
The search scope is mainland NZ (165–180° E, 48–33° S); it does not cover the
Chatham Islands, antimeridian-crossing requests, point clouds or other grids.
Footprints represent whole raster tiles; nodata may exist within a footprint.

`tests/fixtures/stac-samples.json` contains captured public responses. Elevation
and imagery catalogue children and item links are trimmed to seven Auckland
collections, Mt Albert candidates and each collection's first tile. The coastal
catalogue fixture keeps the Mangawhai to Snells 1 m DEM and 1 m DSM child links.
Only the 1 m DEM collection document and item `AY31_10000_0103` are stored.
All remaining source fields are unchanged. The fixture records its capture time
and trim description. Tests use the same parser/search path offline and reject
malformed metadata.

## Point elevation and slope

`slope`, and `point` by default, read
`elevation:new-zealand/new-zealand/dem_1m/2193`, "New Zealand LiDAR 1m DEM",
CC-BY-4.0. On 2026-12-22 it had 424 Topo50 sheets captured 2008 to 2026. LINZ's
[dataset page](https://catalogue.data.govt.nz/dataset/new-zealand-lidar-1m-dem1)
gives the vertical datum as NZVD2016 and the accuracy specification as ±0.2 m
vertical and ±1.0 m horizontal (95%).

Each sheet is a 24,000 x 36,000 cell GeoTIFF with 512-cell LERC2 tiles, nodata
-9999. `scripts/dem.py` reads the TIFF header and the touched tiles by HTTP range
and decodes LERC2 versions 3 to 5. Any other layout is refused with exit 7.
`scripts/boundary.py` selects the cells whose centre falls inside the area.

Sheet metadata lists its source survey tiles as `derived_from` links. The
survey dates come from those tiles that touch the area, up to 12 of them;
`survey_dates_complete` is false beyond that or when a date is missing.
The national DSM lists its surveys the same way. National collection and sheet dates
cover far more than one cell, so `point` reports them as `collection_latest_data`
and `sheet_latest_data`. It sets `latest_data` when the tile that supplied the
sampled height identifies a single dated source survey at the point.

### Slope cross-check

A 200 m square near 168.44, -46.16 in Southland, 40,000 cells of 1 m:

| Source | Mean | Median | Max |
|---|---|---|---|
| `slope`, 1 m cells | 6.64° | 6.26° | 49.99° |
| Environment Southland LiDAR slope service | 6.64° | 6.17° | 50.20° |

Both use Southland LiDAR from the same period, so this checks the calculation
and not the survey. The council median comes from a histogram.
