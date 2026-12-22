# Source notes

Authentication: none

Last verified: 2026-12-22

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

## Classes counted as clear

4 (vegetation) and 5 (bare ground). Cloud shadow (3), cloud (8, 9) and cirrus (10)
are `cloud_or_shadow`. Water (6), snow (11) and no image (0) have their own
labels. The rest are `unclassified`.

## Repeated images

Images are grouped into passes by New Zealand date and satellite. Within a
pass, each map tile is used once, in its newest processing version. A second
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
