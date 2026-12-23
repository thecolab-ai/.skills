# Source notes

Authentication: none

Last verified: 2026-12-23

## Sentinel-2

- Catalogue: `POST https://earth-search.aws.element84.com/v1/search`, collection
  [`sentinel-2-l2a`](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a),
  run by Element 84. Pages are followed until the count equals
  `numberMatched`, otherwise the command fails.
- Images: `https://sentinel-cogs.s3.us-west-2.amazonaws.com/`, read by HTTP range.
  Bands used: B04 (red, 10 m), B08 (near-infrared, 10 m), SCL (class map, 20 m).
- The files are deflate-compressed COGs. `scripts/sentinel.py` reads the header
  and only the tiles that touch the area. `scripts/boundary.py` picks pixels
  whose centre is inside.
- Terms: https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice
  (linked in the output, never fetched).
- Element 84 also hosts a cropping service. It publishes no terms, so this skill
  does not use it.

NDVI is (near-infrared - red) / (near-infrared + red).

## Sentinel-2 classes counted as clear

4 (vegetation) and 5 (bare ground). Cloud shadow (3), cloud (8, 9) and cirrus (10)
are `cloud_or_shadow`. Water (6), snow (11) and no image (0) have their own
labels. The rest are `unclassified`.

## Repeated images

Images are grouped into passes by New Zealand date and satellite, for Landsat too:
at 173.98, -41.55 one Landsat pass appears on four map tiles. Within a pass, each map tile is used once, in its newest processing version. A second
tile is tried only when the first does not cover the area or cannot be read.

## Offset evidence

From processing version 04.00 (25 January 2022) raw values carry an extra 1000.
The host removes it from most images and records that in
`earthsearch:boa_offset_applied`. Every file also advertises an offset of -0.1,
whether or not it still applies, so that field is ignored.

Checked at 175.6, -40.3 and 171.75, -43.9 on 2026-12-22:

| Images | Flag | After subtracting 1000 | Treatment |
|---|---|---|---|
| 04.00, January to March 2022 | false | NDVI 0.77 to 0.87, in line with neighbours | subtract |
| 05.x, January to March 2025 | false | 93% to 99.7% of red pixels hit zero | refuse |
| any version | true | not needed | use as is |
| before 04.00 | false or missing | no offset exists | use as is |

The 2025 flag looks wrong: the offset had already gone. On dry ground the extra
subtraction would not reach zero, and would give a believable but false high
reading. So these images are refused rather than corrected by guesswork.

## Clamped scene

`S2C_59GNM_20261213_0_L2A` (14 December in New Zealand) at 171.75, -43.9 has a
fully clear class map, but 60% of its red values are 1. Taken at face value its
median NDVI is 0.997. Its pixels are kept in
`tests/fixtures/sentinel-scenes.json` and the tests require it to be refused.

## Landsat 8 and 9 (HLS L30 v2.0)

NASA's Harmonized Landsat and Sentinel-2 set, read from Microsoft Planetary Computer.

- Catalogue: `POST https://planetarycomputer.microsoft.com/api/stac/v1/search`,
  collection [`hls2-l30`](https://planetarycomputer.microsoft.com/api/stac/v1/collections/hls2-l30).
  It gives no total, so pages are followed until there is no next one.
- Files: `https://hls2euwest.blob.core.windows.net/`, read by HTTP range with an
  anonymous read token from `/api/sas/v1/token/hls2-l30`. Anyone can get one and it
  lasts under an hour. It is renewed when old or refused, and left out of output.
- Pass list to check against: `POST https://cmr.earthdata.nasa.gov/search/granules.umm_json`,
  `short_name=HLSL30`, `version=2.0`. NASA's Common Metadata Repository, no login. The
  image files it points to need an Earthdata login and are not used.
- Bands: B04 (red), B05 (near-infrared), Fmask (quality bits). Signed 16-bit
  values, scale 0.0001, no offset, -9999 for no data; Fmask uses 255. The file's own
  metadata is checked, and a file laid out differently is refused.
- Reflectance is adjusted to an overhead view. Sentinel-2 L2A is not.
- Grid: UTM with **negative northings**, although some Chatham Islands records carry
  a south zone code. The skill relies on the file and ignores the label.
- The collection states 2020 as its start. A few 2017 and 2018 images exist and are not used.
- Terms: https://www.earthdata.nasa.gov/learn/use-data/data-use-policy (linked in the output,
  never fetched). The host's record gives no licence text. Citation: https://doi.org/10.5067/HLS/HLSL30.002
- Layout and bit tables: https://hls.gsfc.nasa.gov/data-products/ and the files'
  metadata. The PDF user guide could not be downloaded on 2026-12-23.

| Fmask bit | Meaning | Label |
|---|---|---|
| 0, 1 | cirrus, cloud | `cloud_or_shadow` |
| 3 | cloud shadow | `cloud_or_shadow` |
| 2 | within 150 m of cloud or shadow | `next_to_cloud` |
| 4 | snow or ice | `snow_or_ice` |
| 5 | water | `water` |
| 6 and 7 both set | high aerosol | counted in `high_aerosol_share`, not masked |

Only pixels wholly inside the boundary are used, because a 30 m edge pixel is
largely hedge, track or neighbour. Sentinel-2 uses pixels whose centre is inside.

### Why high aerosol is not masked

NASA does not recommend using these pixels. Around 171.75, -43.9 on 10 December 2026 the
flag covered about half of the clear ground, and it was the bare and dry half (median
NDVI 0.38, against 0.64 where aerosol was low). Masking it would refuse browned-off
paddocks and leave only the green part of mixed ones, a false high reading. The same
pixels in NASA's Sentinel-2 image three days later agreed about as well with the flag as
without it: correlation 0.93 and 0.95, median difference -0.035 and -0.014.

### Holes in Microsoft's copy

Compared with NASA's index on 2026-12-23, by a separate script, at eight places from
2020 to 2026: 2,430 passes listed, 78 not held. 27 of those are from March 2026 and 13 from April 2023.
At 171.75, -43.9 the 0% cloud pass of 6 March 2026 (New Zealand date) is one.

| Trap | Evidence | Handling |
|---|---|---|
| Two forms of image name in NASA's index, with and without `.v2.0` | `producer_granule_id` and `GranuleUR` of one image differ | Passes are matched by the moment they were taken |
| Wrong satellite in Microsoft's record | `HLS.L30.T60HUD.2022159T215947` says Landsat 8; NASA and the USGS product name say 9 | The same |
| One pass on several map tiles | Times differ by up to about 30 seconds | Images within 5 minutes are one pass |
| Delivery time | Files from the latest 75 days arrived 1 to 9 days after the pass, usually 1 to 4. A few came after 30 or more | Absent passes under 14 days old are `not_available_yet` |

Passes from before 2020 are not compared: this skill does not claim to cover them.

### NASA's Sentinel-2 half

HLS also holds Sentinel-2 (`hls2-s30`). It is not read: those are the same passes this
skill already has, so using both would count them twice.

### Checked on 2026-12-23

At 171.75, -43.9 (100 m circle, 21 whole pixels):

| New Zealand date | Satellite | Result |
|---|---|---|
| 25 November | Landsat 9 | cloud on every pixel |
| 3 December | Landsat 8 | cloud on every pixel |
| 11 December | Landsat 9 | clear, NDVI 0.816 |
| 19 December | Landsat 8 | cloud on every pixel |

Seven readings, including the Chathams and East Cape, were recomputed with a separate
reader and matched to three decimals and to the pixel.
