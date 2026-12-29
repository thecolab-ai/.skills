# Source notes

- Primary owner: NOAA Space Weather Prediction Center
- Primary source: https://services.swpc.noaa.gov/json/ovation_aurora_latest.json
- Data licence: NOAA National Weather Service public domain unless otherwise marked. See https://www.weather.gov/disclaimer
- Declared outbound hosts: services.swpc.noaa.gov
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-26

The public SWPC JSON directory lists ovation_aurora_latest.json. Read
the latest snapshot without caching. No history or paging. Require 360 × 181
entries with the documented column order. Reject repeated positions.
Skip and identify malformed records, including raw Aurora values outside
the integer range 0–100. The skipped list covers the whole feed. The
requested total counts grid positions even if their values are unreadable. Translate east longitudes over 180 by
subtracting 360. Use the requested sign at the date line.

Observation Time supplies latest_data. Forecast Time must follow it by
0–120 minutes. Allow up to two minutes of positive observation clock skew.
Fail with 6 on an incomplete grid, wrong format or no readable requested points, 2 on invalid coordinates
or boxes containing no grid point, 4 on blocking or rate limits and 5 on
transport failures. Never interpolate a missing value.

The fixture contains 13 selected triples and the original metadata.
Offline checks pad out other grid positions with synthetic values.
