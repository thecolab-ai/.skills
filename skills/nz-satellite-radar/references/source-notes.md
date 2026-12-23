# Source notes

Authentication: none

Last verified: 2026-12-23

- Catalogue: `POST https://planetarycomputer.microsoft.com/api/stac/v1/search`,
  collection [`sentinel-1-rtc`](https://planetarycomputer.microsoft.com/api/stac/v1/collections/sentinel-1-rtc),
  run by Microsoft. The reply gives no total, so pages are followed until there
  is no next link. The untouched ground-range product (`sentinel-1-grd`) is not
  corrected for terrain and is not used.
- Read access: `GET https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-1-rtc`
  returns a query string that lasts about 45 minutes. It is asked for without an
  account, kept in memory, renewed when it runs out or is refused once, and kept
  out of all output.
- Images: `https://sentinel1euwestrtc.blob.core.windows.net/`, read by HTTP range.
- Pass list to check against: `POST https://api.daac.asf.alaska.edu/services/search/param`,
  the public search of the Alaska Satellite Facility (ASF), no login. It is asked for
  ground-range images (GRD), which the corrected ones are made from. The image files
  need an Earthdata login and are not used.
- The collection's description says "A Planetary Computer account is required to
  retrieve SAS tokens to read the RTC data." Anonymous requests worked on
  2026-12-23. That can change without notice.

## Files

One file per band. Little-endian TIFF, float32, deflate, floating-point
differencing (predictor 3), 512-pixel tiles, 10 m pixels in UTM zone 59 or 60
south, no-data -32768. The file metadata says `SARPixelContent: intensity` and
`Scale: linear`, so values are linear power. Any other layout is an error.

Pixels are used when their centre is inside the area. VV and VH are averaged over
the same pixels. dB is 10 log10 of the mean.

## What the catalogue gets wrong

| Trap | Evidence | Handling |
|---|---|---|
| Wrong grid for many images from 21 September to 30 December 2024 | 244 of the 459 New Zealand images from 15 September 2024 to 31 January 2025 had an upside-down grid, with corners up to 1.3 km from the file header. Matching a 3 km square against neighbouring dates at one place showed the file headers were right to the pixel | Position comes from the file header only |
| Footprints up to 1.4 km from the real pixels | Measured at 18 slice edges from 2018 to 2026 | The search reaches 0.05 degrees past the area |
| Satellite names in two spellings | `SENTINEL-1A` and `sentinel-1a` | Treated as the same |

## Holes in Microsoft's copy

Compared with ASF on 2026-12-23, by a separate script, at eight places from 2019 to
2026: 4,691 passes listed, 203 not held. Holes are in every year, with most in 2024
and in April and May 2026.

- A pass is one satellite and absolute orbit number. The names differ at the end
  (ASF's four-character code, Microsoft's `rtc`), so they are not compared.
- Sometimes the pass is held but the slice over the area is not: four cases at eight
  places, one at 175.6, -37.9 on 17 January 2026. This is checked when the images held
  show too little of the area, by whether one falls within the times of the listed slice.
- A listed slice counts only if its outline reaches the centre or an edge point of the
  circle, or a corner of the boundary. The search box is wider, and rounded.
- Files from the latest 75 days arrived within a day of the pass, but for a few that
  took 6 to 12 days. Absent passes under 14 days old are `not_available_yet`.
- Over the Chatham Islands ASF lists stripmap passes (mode S6), about 29 a year in 2026.
  Microsoft's collection only has the wide mode (IW).
- ASF is not perfect either: two Sentinel-1D passes held by Microsoft in 2026 (orbits
  2893 and 2922) were not in its list. Such passes are read as usual.

## Slices

A pass comes as several images that meet end to end, with no gap and at most a stray
shared pixel. A
paddock on a join is read from both and reported once. In about half of passes
over New Zealand the slices change from UTM zone 60 to 59; pixels on the far side
are then matched by position to the nearest pixel, a shift of up to 7 m.

## Unmarked edge filler before March 2018

Images from 2014 to 2017 have up to about 190 pixels of constant filler (near
-53 dB) inside each side edge, then a strip of falsely low values. Neither is
marked as no-data. Images checked from 21 March 2018 on had none. ESA changed its
processor that month. So older images are not read, and any image with over 1% of
VV pixels below -40 dB is refused as `unusable_values`.

## Years and satellites

Sentinel-1B read orbit 81 to December 2021, then 1A, then 1C. Over central
Hamilton, 20 readings on that orbit from the same weeks of 2019 to 2026 had a
median VH between -11.7 and -12.5 dB, with no step where the satellite changed.
Single dates over plantation forest moved by over 3 dB, which is the ground or
the weather. This is why `compare-years` stays within one orbit.

## A bright object

At 171.75, -43.9 a small object about 90 m to the west reflects VH strongly, but
only towards orbit 73. There VH reads -7.1 dB on the mean and -14.3 dB on the
middle pixel; the other two orbits read about -13 dB on the mean. It was there in
2024, 2025 and 2026. The pass of 14 December 2026 is kept in
`tests/fixtures/sentinel-pass.json`.

## Independent check

On 2026-12-23, 23 readings at 9 places were recomputed with a separate program
(its own projection, polygon test and TIFF decoder). The 21 within one image
matched to six decimals. The two across a slice join matched to 0.01 dB.
