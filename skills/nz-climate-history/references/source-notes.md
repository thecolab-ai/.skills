# Source notes

Last verified: 2026-12-22
Authentication: none
Host: `www.ncei.noaa.gov`. Its `robots.txt` disallows `/data*` and `/orders*`; none of the
paths below start with those.

| Use | Endpoint |
|---|---|
| Station lists | `/access/services/search/v1/data?dataset=...&bbox=...` |
| Daily values | `/access/services/data/v1?dataset=daily-summaries&units=metric&includeAttributes=true` |
| Hourly values | `/oa/global-historical-climatology-network/hourly/access/by-year/YEAR/psv/GHCNh_STATION_YEAR.psv` |

Product pages: [GHCN-Daily](https://www.ncei.noaa.gov/products/land-based-station/global-historical-climatology-network-daily),
[GHCNh hourly](https://www.ncei.noaa.gov/products/global-historical-climatology-network-hourly).

## Coverage on 22 December 2026

- Daily: 15 NZ stations, including Raoul, Campbell, Enderby and the Chathams. Seven ran
  to 9 December 2026. Gisborne, New Plymouth, Hokitika, Christchurch, Kaitaia and Raoul
  stopped on 24 August 2025, Kaikoura on 11 December 2025 and the Chathams in 2005.
- Hourly: about 50 NZ stations have a 2026 file. Lag seen: 3 to 6 days.
- `latest_data` is the newest value in the answer, not in the whole record.
- Queenstown, Dunedin, Nelson, Hamilton and Napier have hourly records only.

## Daily values

Flags come from [readme.txt](https://www.ncei.noaa.gov/pub/data/ghcn/daily/readme.txt).

- Any quality flag means the value failed a check. The CLI sets it to null and lists it.
- Rain of 0 with measurement flag `H` means "0, or the amount could not be calculated".
  Flags `I` and `P` mean no rain report was received. All three become null and are listed.
- Flags `A`, `C` and `E` are totals for part of a day. They count, but the answer
  is marked `partial`, their dates are in `part_day_dates`, and the total can be too low.
- NOAA says values with source flag `S` come from shared synoptic reports and "may differ
  significantly" from true daily data, particularly for rain.
- UTC day: on 27 January 2023 the daily value (238.5 mm) matched the 24-hour report at
  23:00 UTC (238.6 mm), and daily means matched means over UTC days. Station-reported
  maximums and minimums can cover a different 24 hours. Older values from other sources
  may use another day boundary.

## Hourly values

Codes come from the [GHCNh documentation](https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/doc/ghcnh_DOCUMENTATION.pdf).

- File times are UTC. The CLI converts to `Pacific/Auckland`, or `Pacific/Chatham` for the
  Chathams, and treats `--from` and `--to` as local dates.
- Quality codes 2, 3, 6 and 7, and any lower-case letter, are suspect or failed. The value
  becomes null and is listed with its code. A blank code means no check failed or none ran,
  so an odd extreme still deserves a look at the hours around it.
- `rain_reports` keeps each report with its period. Dunedin reports near-identical amounts
  an hour apart (05:00 and 06:00 UTC), and its nominally hourly field only appears at 6-hourly
  times, so `period_hours` is null for that field.
- Files are 5 to 12 MB per station and year.

## Citation

Menne, M.J., et al. (2012): Global Historical Climatology Network - Daily (GHCN-Daily),
Version 3. NOAA National Climatic Data Center. doi:10.7289/V5D21VHZ.
