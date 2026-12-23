# Source notes

- Primary owner: Tasmanian Department of State Growth
- Primary source: https://www.transport.tas.gov.au/__data/assets/file/0011/557615/tas_gtfs.zip
- Data licence: CC BY 4.0
- Declared outbound hosts: www.transport.tas.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Each command reads the official GTFS ZIP (about 26 MB on verification).
There is no paging. All matches are returned. The feed_info.txt validity
range supplies latest_data and the feed version identifies the snapshot.
Reject expired and future snapshots. Apply weekly calendar flags followed
by calendar_dates.txt additions and removals. Exclude pickup type 1 and
each trip's last stop even if it permits boarding, as on Derwent Ferries.
Timepoint 0 indicates an approximate time.

Code 2 covers unmatched filters, no scheduled pickups and dates outside
coverage. Codes 4 and 5 indicate a block or unavailable service. Code 6
indicates invalid or stale data. Run scripts/test_contract.py offline and
scripts/smoke_test.py for fixture and live checks with Python 3.
