---
name: nz-stac
description: "Read ground elevation at a New Zealand point, and slope and aspect for a paddock, drawn boundary or circle, from LINZ 1 m LiDAR tiles. Also finds LINZ elevation, coastal LiDAR and aerial imagery collections, COG tiles and paired aerial survey coverage. Use for how high, how steep, which way it faces, DEM/DSM and RGB/infrared tile footprints. Not for soil, land use or satellite greenness, and it gives no verdict against any slope rule."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Toitū Te Whenua Land Information New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-STAC-HTTPS"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://nz-elevation.s3.ap-southeast-2.amazonaws.com/catalog.json"
  thecolab.allowed_domains: "nz-elevation.s3.ap-southeast-2.amazonaws.com,nz-imagery.s3.ap-southeast-2.amazonaws.com,nz-coastal.s3.ap-southeast-2.amazonaws.com"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ STAC

Find datasets and Cloud Optimised GeoTIFF (COG) tile URLs in LINZ's public
`nz-elevation`, `nz-imagery`, and `nz-coastal` AWS buckets, hosted in
`ap-southeast-2`. Python 3.10+, stdlib only; no AWS credentials, boto3, or
LINZ Data Service key. `point` and `slope` read only the parts of each elevation
file they need. Coastal commands return collection metadata and COG
hrefs only. They do not download DEM or DSM rasters.

## Workflow

1. Run `collections` with the bucket kind and optional region. Copy the returned
   `collection` selector (kind plus published path), or use its HTTPS
   `collection.json` URL. `info` returns the upstream STAC id and full metadata.
2. Check capture interval, product and resolution with `info`. DEM represents
   terrain; DSM includes surface features. Use the source capture dates for
   freshness, rather than its processing/update date.
3. Use a small WGS84 bbox to find tiles. `--format geojson` emits a
   FeatureCollection of the actual STAC footprints. Assets are public HTTPS COG
   URLs. `tiles` fetches bounded JSON metadata only, never raster files.
4. To compare aerial surveys, pick two different imagery selectors from
   `collections` and use `pairs` with a small bbox. Each pair includes a
   shared footprint inside the bbox, earlier and later capture evidence,
   source metadata and COG links. Read the capture basis and coverage limits
   in [source notes](references/source-notes.md).
5. For the height at a point, use `point`. It reads the national LiDAR 1 m DEM
   unless `--collection` names another elevation DEM or DSM. Check
   `sampling_status`: `sampled`, `nodata`, `no_tile`, or `sampling_required`
   when the file's compression is not LERC. In that last case run the returned
   `gdallocationinfo` command with GDAL. Coastal collections are not accepted.
   Give the height with its survey date; see "Point dates" below.
6. For slope and aspect, use `slope` with a circle or a GeoJSON boundary. Always
   report the cell size with the figure, and `valid_share` when the status is
   `partial`. See "Slope" below.

## Commands

Run from the repository root, or use an absolute path to `scripts/cli.py`.

```bash
python3 skills/nz-stac/scripts/cli.py collections --kind elevation --region auckland --json
python3 skills/nz-stac/scripts/cli.py collections --kind imagery --region auckland --json
python3 skills/nz-stac/scripts/cli.py collections --kind coastal --region auckland --limit 20 --json
python3 skills/nz-stac/scripts/cli.py info coastal:auckland/mangawhai-to-snells_2025/dem_1m/2193 --json
python3 skills/nz-stac/scripts/cli.py tiles coastal:auckland/mangawhai-to-snells_2025/dem_1m/2193 --bbox 174.59,-36.01,174.60,-36.00 --limit 5 --json
python3 skills/nz-stac/scripts/cli.py info elevation:auckland/auckland-part-1_2024/dem_1m/2193 --json
python3 skills/nz-stac/scripts/cli.py tiles elevation:auckland/auckland-part-1_2024/dsm_1m/2193 --bbox 174.715,-36.905,174.725,-36.895 --json
python3 skills/nz-stac/scripts/cli.py tiles elevation:auckland/auckland-north_2016-2018/dem_1m/2193 --bbox 174.715,-36.905,174.725,-36.895 --format geojson
python3 skills/nz-stac/scripts/cli.py tiles imagery:auckland/auckland_2024_0.075m/rgb/2193 --bbox 174.715,-36.905,174.725,-36.895 --format geojson
python3 skills/nz-stac/scripts/cli.py tiles imagery:auckland/auckland_2024_0.075m/rgbnir/2193 --bbox 174.715,-36.905,174.725,-36.895 --limit 5 --json
python3 skills/nz-stac/scripts/cli.py point --lon 168.44 --lat -46.16 --json
python3 skills/nz-stac/scripts/cli.py slope --lon 168.44 --lat -46.16 --radius 100 --json
python3 skills/nz-stac/scripts/cli.py slope --boundary paddock.geojson --over 15 --json
python3 skills/nz-stac/scripts/cli.py point --lon 174.72 --lat -36.9 --collection elevation:auckland/auckland-part-1_2024/dem_1m/2193 --json
```

Every data command supports `--json`. `tiles`, `point` and `pairs` also support
`--format geojson`. Human output is the default.

## Point dates

- `latest_data` is the capture end for a sampled cell with a single known,
  dated source survey. If the cell still needs sampling, has no height, or
  has uncertain survey attribution, `latest_data` is null and
  `local_capture_certain` is false. Pass on the reason in `local_capture_note`.
- For a sampled cell, `surveys` describes the source surveys for the tile that
  supplied the height. `local_latest_survey` is the newest known end among them.
  When sampling is required, these fields retain capture evidence from the
  touching tiles.
- `collection_latest_data` is the newest survey anywhere in the collection, and
  `sheet_latest_data` the newest on that map sheet. Never quote either as the
  date of the height.

## Slope

- **Method.** The 1 m cells are averaged into 1, 5 and 10 m blocks, then sloped
  with Horn's 3x3 window. All three are returned because the answer depends on
  it: one Southland block has 11.2% of cells over 10° at 1 m, and 2.8% at 10 m.
  1 m picks up banks, ruts and drains. 10 m shows the lie of the land.
- **Never quote only the mean.** Give the median, `p90` and
  `share_over_threshold` (set by `--over`, default 10°) with their cell size.
- **Aspect** is the downhill direction from the 10 m blocks, with the share
  facing each way and the share under 2°.
- **Limits.** One Polygon or MultiPolygon, up to 100 ha, inside a box of up to
  300 ha. Circles are 10 to 560 m in radius. Blocks may cross map sheets.
- **Gaps.** `complete`, `partial` or `no_data`. `valid_share` is for 1 m cells
  only; `coverage` gives the cells found at each size, and near the edge of the
  LiDAR the 10 m slope and aspect lose more of the area. There is no
  fallback to the 8 m contour map: it read 0.07° on a block that LiDAR puts at
  about 6°.
- **Dates.** `surveys` lists each source survey whose tiles cover the area. Where
  there are several, LINZ does not say which one supplied each cell. The ground
  may have been earthworked since.
- **No verdicts.** This reports slope. It does not say whether a rule is met.

## Bounds and interpretation

- `--bbox` is `minLon,minLat,maxLon,maxLat`. Longitude comes first. Tile search
  supports mainland NZ Topo50 tile names in EPSG:2193; unsupported grids fail
  clearly. Chatham Islands need a different CRS.
- Collections default to 100 records, capped at 200 per request. Use `--offset`
  and `--limit` for another slice. `matched` is the catalogue count after region
  filtering. The coastal catalogue has more collections than the default page,
  so an unfiltered coastal listing is truncated. Listings derive year, resolution
  and product from published names and paths; licence is null until `info` or
  tile metadata supplies it. Hillshade paths stay `unknown` rather than DEM or DSM.
- `point` accepts elevation DEM and DSM collections only. A coastal selector is
  rejected. Use `tiles` for coastal COG hrefs. OpenAerialMap and Copernicus GFM
  are different publishers and are not kinds of this skill.
- Tile results default to 20, capped at 50. At most 100 nearby item JSON files
  are candidates; a larger bbox fails with a request to narrow it. `truncated`
  means at least one additional matching footprint exists. Results include
  `candidates` and `items_inspected`; there is no unbounded item crawl.
- JSON envelopes and records carry `source_url`, `publisher`, `licence`,
  `retrieved_at` (UTC) and `latest_data` (capture end, or the catalogue title's
  stated year range). Unknown metadata stays null. `point` differs: see "Point dates".
- Elevations are metres. The national DEM uses NZVD2016; other collections leave
  `vertical_datum` null, so check their own documentation. LINZ states ±0.2 m
  vertical accuracy (95%) for the national DEM.
- `point` returns all discovered touching tiles up to four, with an explicit
  truncation flag. `no_tile` means no intersecting tile in that collection.
  It does not mean the location has no elevation in other collections.

Read [references/source-notes.md](references/source-notes.md) for the static
STAC schema, tile-grid method, exact Auckland selectors and source limits.
Verify the skill with `scripts/test_contract.py` (deterministic fixtures) and
`scripts/smoke_test.py` (bounded live Auckland, paired imagery and Southland
slope probes, plus
16-byte COG ranges for the existing elevation checks).
