# Source notes

- Primary owner: NASA LANCE FIRMS (Fire Information for Resource Management System)
- Primary source: https://firms.modaps.eosdis.nasa.gov/data/active_fire/
- Declared outbound hosts: firms.modaps.eosdis.nasa.gov
- Authentication: none. The FIRMS web API needs a key; these files do not
- Last verified: 2026-12-22

## Files

`<product>_Australia_NewZealand_<24h|48h|7d>.csv`, about 0.3 MB for 24 hours and 2 MB
for 7 days. They cover Australia too, so the CLI filters to 166 to 179 E and 34 to
47.5 S. Times are UTC, with `acq_time` as HHMM.

| Satellite | Path | Pixel |
| --- | --- | --- |
| NOAA-20 | `noaa-20-viirs-c2/csv/J1_VIIRS_C2` | 375 m |
| NOAA-21 | `noaa-21-viirs-c2/csv/J2_VIIRS_C2` | 375 m |
| MODIS (Terra and Aqua) | `modis-c6.1/csv/MODIS_C6_1` | 1 km |

Suomi NPP (`suomi-npp-viirs-c2`) is left out. On 2026-12-22 its files answered HTTP 200
with a header and no rows, and had not changed since 12 November 2026.

## Failure rules

- A file with no rows for all of Australia and New Zealand is a dead feed, not zero fires.
- A file whose newest row is over 36 hours old, or older than the window asked for, is
  refused as out of date: it cannot show that the period was clear.
- Missing columns, cut-off rows and impossible values are schema failures (code 6).
  When all feeds fail, a schema failure decides the exit code, then a block or rate
  limit, then an outage. The message names every feed, and `retry_after` is the longest
  wait any of them asked for.
- The command returns partial results if at least one feed is usable. JSON responses
  list each failed feed's file, code, message and any `retry_after` in `meta.satellites_not_checked`.
- The smoke check probes NOAA-20 and NOAA-21 separately, with an 80-second timeout
  for each. A schema failure, an empty or out-of-date file, or HTTP 404
  or 410 on either feed fails smoke.
  Unavailable or timed-out feeds are reported as skips. Both feeds must be usable
  for the live check to pass.
- `latest_data` is the newest detection anywhere in the file, usually over Australia.

## Terms

- robots.txt on the host allows `/` and does not list `/data/` as disallowed.
- NASA's collection record for the NOAA-20 product (`VJ114IMGTDL_NRT`, read from
  cmr.earthdata.nasa.gov on 2026-12-22) says: use constraints "None. See disclaimer",
  `FreeAndOpenData: true`, access constraints "No constraints".
- NASA's LANCE pages, read through a search engine because they blocked direct requests,
  say the data is provided "as is" and ask anyone passing it on to repeat or link the
  disclaimer.
