# Monthly time series

- Authentication: none
- Last verified: 2026-12-23
The [CKAN resource](https://data.gov.au/data/api/3/action/resource_show?id=cf663ed1-0c5e-497f-aea9-e74bfda9cf44)
supplies the size and URL for the full monthly CSV. No key is required. The
CLI checks both before using the extract. It checks the month label against
Year and Month_Num, and expects the industry network total for the chosen
month. Historical counts can be fractional, blank or internally inconsistent.
They are left as published with row warnings.

See BITRE's [series notes](https://data.gov.au/data/dataset/29128ebd-dbaa-4ff5-8b86-d9f30de56452/resource/69e214b9-b66f-4636-9c84-3efda2d0d8ae/download/otptimeserieswebnotes.txt)
for gate-time definitions and reporting coverage. The notes describe a 2016
airline list and route thresholds. Use the actual rows for a given month.

Fixture credit: Bureau of Infrastructure and Transport Research Economics,
Australia, [Domestic Airlines - On Time Performance](https://data.gov.au/data/dataset/domestic-airline-on-time-performance),
sourced on 23 December 2026, CC BY 3.0 Australia. Selected rows only, line
endings normalised. Run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` for a live network summary with Python 3.
