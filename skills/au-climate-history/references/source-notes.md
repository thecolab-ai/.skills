# Source notes

- Primary owner: NOAA National Centers for Environmental Information
- Primary source: https://www.ncei.noaa.gov/access/services/data/v1
- Data licence: Cite GHCN-Daily, third-party rights may apply
- Declared outbound hosts: www.ncei.noaa.gov
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

One metric daily-summaries request with station name, location and
attributes included. Report a location only when valid latitude, longitude and
elevation triples agree. The latest data date is the last accepted daily report.
Australian national entries use ASN00 plus a six-digit station
number. The [GHCN-Daily product page](https://www.ncei.noaa.gov/products/land-based-station/global-historical-climatology-network-daily)
describes the international contributions. Availability and update frequency
vary. This is a historical query with no live freshness guarantee. Confirm
the date range using latest_data and measurement counts. UTC+11 sets an
upper bound on calendar dates for mainland stations and Tasmania, without
shifting any observation date.

[Flag definitions](https://www.ncei.noaa.gov/pub/data/ghcn/daily/readme.txt)
are measurement, quality, source and sometimes observation time. Lowercase
a indicates Australian Bureau of Meteorology data. Withhold nonblank quality
flags. For precipitation, T denotes trace, H/I/P can mask unreported
precipitation, and A/C/E represent shorter periods. B/D/F/G cover 24 hours.
F is a sum of two 12-hour reports.
H on temperatures denotes extremes derived from hourly values. Unsupported
measurement flags are withheld. The shortened Darwin JSON structure uses
illustrative numbers because reuse rights are unspecified.

The empty fixture is the January 1800 reply for ASN00066037. A verified empty station month exits 0 with `results: []`. Unreadable data still exits 6.
