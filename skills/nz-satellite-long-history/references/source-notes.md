# Source notes

Authentication: none

Last verified: 2026-12-23

- Service: ORNL DAAC TESViS, `https://modis.ornl.gov/rst/api/v1/`.
  `{product}/dates` lists the periods; `{product}/subset` returns all layers of
  the pixel. The limit is ten periods a request.
- Products: MODIS Collection 6.1 MOD13Q1, MYD13Q1, MOD11A2 and MYD11A2.
- Terms: https://earthdata.nasa.gov/earth-observation-data/data-use-policy (linked in
  the output, never fetched).
- Rules come from the MOD13 and MOD11 Version 6.1 user guides at
  modis-land.gsfc.nasa.gov/pdf/.

## HTTP 400 means three things

| Message | Treated as |
|---|---|
| `No data available for time period` | nothing held: `not_held` |
| `MODIS Subset Creator failed processing request` | the service's own failure |
| anything else | a changed service, exit code 6 |

The second kind names one period but fails the whole request, so the others are
asked for again without it. On 23 December 2026 the newest Aqua greenness period
(25 November) was listed but failed at every point tried, and the one before it
failed at Lake Taupo. Repeats failed too, so the skill does not retry.

## Greenness rules

Values are divided by 10,000. The valid range is -2,000 to 10,000, fill -3,000.

| Refused as | When |
|---|---|
| `no_data` | fill value, pixel reliability -1, or quality 65535 |
| `water` | land/water bits 11-13 say ocean, shallow inland or deep inland water |
| `cloud` | reliability 3, bits 0-1 = 10, or the mixed cloud bit 10 |
| `snow_or_ice` | reliability 2, or bit 14 |
| `quality_too_low` | bits 0-1 = 11, or usefulness 1101 and above |

The guide says greenness is not computed over water, but Lake Taupo came back as
-0.095 with "marginal" reliability, so the water bits are checked here.
Reliability 1 is kept as `marginal`. Possible shadow, high aerosol and coast or
ephemeral water are kept and named in `flags`.

The day-of-year layer gives the date. In periods that start in late December, low
day numbers belong to the next year. One Aqua period (from 26 December 2016)
gives a day outside its own 16 days; it is kept with `date_unknown`.

## Temperature rules

Kelvin is the value times 0.02; output is Celsius. The valid range is 7,500 to
65,535, fill 0. Refused: quality bits 0-1 = 10 (`cloud`) or 11 (`no_data`), and a
stated average error over 3 K (`quality_too_low`). Quality bits are read as a
reason only where the value is missing, as the guide advises. An 8-day average is
counted in a window when its middle day is in it.

## Dates

NASA's day is UTC. Terra passes New Zealand by day at about 19:00 to 24:00 UTC,
the next day here. Aqua passes at about 01:00 to 07:00 UTC, the same day. This was
checked against NASA's pass list for 2003 to 2026, from Southland to the Chathams.
Temperature pass times are local solar time, UTC plus longitude / 15 hours.

## Checked against the original files

On 23 December 2026, 14 readings from Canterbury, East Cape and the Chathams
matched the original files, read separately from another host. For East Cape in
July 2019 the 8-day averages also matched NASA's daily product to 0.01 C, on the
same clear days.

## What NASA says about the drift

- [Terra](https://terra.nasa.gov/): crossed the equator at 10:30 until 2020, and at
  08:32 by November 2026. "Terra will stop collecting science data on December 1,
  2026." The orbit changes "did not reduce the data quality".
- [MODIS Land](https://modis-land.gsfc.nasa.gov/news.html): Aqua left 13:30 in July
  2021 and was expected to reach 15:50 around August 2026. The change means "lower
  solar elevations leading to more prevalent shadows".
- [Known issues](https://landweb.modaps.eosdis.nasa.gov/knownissue?sensor=MODIS&sat=Terra&as=61):
  drift has affected "pixel size, spacing, scan gaps, bowtie overlap, and diurnal
  cycle sampling".

No NASA statement was found that puts a size on the effect on temperature trends.
At 171.75, -43.9 Terra's average daytime pass moved from 10.3 h solar in 2001 to
8.4 h in 2026. That a surface temperature change can come from pass time alone is
this skill's reading of those facts.

## VIIRS left out

VNP13A1, VNP09A1, VNP09H1 and VNP21A2 on this service stop in April or May 2024.
They are coarser than MODIS greenness, start only in 2012 and are not current, so
they would add little to a 2000 to 2026 record.
