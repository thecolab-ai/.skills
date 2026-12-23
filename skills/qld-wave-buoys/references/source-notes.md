# Source notes

- Primary owner: Queensland Government
- Primary source: https://apps.des.qld.gov.au/data-sets/waves/wave-7dayopdata.csv
- Data licence: CC BY 4.0
- Declared outbound hosts: apps.des.qld.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [data dictionary](https://www.data.qld.gov.au/dataset/coastal-data-system-near-real-time-wave-data/resource/2bbef99e-9974-49b9-a316-57402b00609c)
covers one rolling download. The first line gives the issue time. DateTime
is AEST, cross-checked against epoch seconds with a one-minute tolerance
for observed differences. The latest DateTime per site wins regardless of
row order. `latest_data` is the maximum of the returned observation times.

| CSV | Meaning |
| --- | --- |
| Hs | Significant wave height, average of the highest third in the record |
| Hmax | Largest wave height in that record |
| Tp | Period of the most energetic waves |
| Tz | Zero upcrossing period |
| SST | Approximate sea surface temperature |
| Direction | Peak wave direction, degrees from true north |

Blank measurements and the negative sentinel -99.90 are treated as unknown.
This station lookup omits positions and currents. It cannot certify instrument
quality or detect a station omitted entirely by the publisher.

JSON errors use 2 for invalid input or unknown site, 4 for blocks and rate
limits, 5 for unavailable sources and 6 for malformed or stale files.
Run scripts/test_contract.py offline and scripts/smoke_test.py for one
live probe with Python 3.
