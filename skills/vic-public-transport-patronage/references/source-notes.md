# Source notes

- Primary owner: Department of Transport and Planning, Victoria
- Primary source: https://opendata.transport.vic.gov.au/dataset/1ab35aa9-f21d-4f00-939b-60dade427d45/resource/07141b34-08f7-430e-bf83-99e9462cc59f/download/monthly_public_transport_patronage_by_mode.csv
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: opendata.transport.vic.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [DTP catalogue](https://opendata.transport.vic.gov.au/dataset/monthly-public-transport-patronage-by-mode)
publishes the CSV above and exposes its records through CKAN datastore_search.
Read the entire resource in one GET with limit 1000. Require an exact total,
all six mode columns and consecutive months. Estimated or mismatched totals,
including unexpected second pages, fail with code 6. Blocks return 4,
transport failures 5 and unknown months 2.

`latest_data` is the last observed month. The local stale warning allows two
months of publication lag plus the unfinished calendar month. In November
2024 the Regional bus field contained trailing text in both the CSV and
DataStore. The CLI reports that cell as unknown without estimating a correction.

The fixture keeps three consecutive records and adjusts the total to match.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for fixture
and live checks using Python 3.
