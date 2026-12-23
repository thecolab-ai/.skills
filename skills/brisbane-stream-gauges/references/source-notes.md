# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/telemetry-sensors-rainfall-and-stream-heights
- Data licence: CC BY 4.0
- Declared outbound hosts: data.brisbane.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

One Explore API v2.1 request reads the sensor metadata directory (98 at
verification, limit 100). Fail if total_count differs from the rows read.
A second request reads the latest 12 rows by measured descending from the
rolling 72-hour data. Require adjacent five-minute intervals. Council
describes ten-minute updates. Allow 30 minutes from the latest interval for
publication delays and two minutes of clock skew. No cache.

Lowercase each sensor ID to join the observation columns. The directory
included E1607 without an observation column. Return null with a reason
when the column is missing or the window contains no numeric reading.
Each stream or rainfall sensor retains its own units and observation time.

Unknown filters exit 2, access refusals and rate limits 4, network failures
5, invalid or stale data 6. Treat errors as unknown. The fixture trims the
two Brisbane City Council datasets to four sensors and twelve intervals
from 23 December 2026, under CC BY 4.0.
