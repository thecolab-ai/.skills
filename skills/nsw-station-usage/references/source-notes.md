# Source notes

- Primary owner: Transport for NSW
- Primary source: https://opendata.transport.nsw.gov.au/data/dataset/3977df59-a1fa-422e-91ff-cfaeac355cc9/resource/f8bb2918-0540-4bb3-9ccf-f7aef04d4249/download/entry_exit.csv
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: opendata.transport.nsw.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Get [catalogue metadata](https://opendata.transport.nsw.gov.au/data/api/3/action/package_show?id=train-station-entries-and-exits-data)
and one complete CSV with a matching byte count. Check headers and pair
Entry and Exit by month, station and type. Flag missing, invalid or
duplicate counts as unknown.
No pagination. Use the date portion of last_modified as supplied without
assuming an offset. latest_data is the maximum reporting month across
the file's identifiable Entry and Exit records with the expected columns.
Rejected rows cannot set the default month. If a damaged row duplicates
an identifiable event, its count is unknown. Flag releases over two months
behind the Sydney calendar.

The resource title says from November 2024 but the verified file includes
October 2024. Warn that coverage is uncertain for that month. Do not join
to retired series or infer transfer behaviour. The publisher describes the
UNKNOWN category in the dataset notes.

The fixture selects Central, Manly and UNKNOWN rows for two months from
the file modified 9 December 2026. Run scripts/test_contract.py for missing
pairs and withheld counts. scripts/smoke_test.py reads the latest month.

Transport for NSW robots.txt excludes /search/ and /search? and permits the direct dataset requests used here.
