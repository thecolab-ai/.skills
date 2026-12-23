# Source notes

- Primary owner: Victorian Department of Transport and Planning
- Primary source: https://opendata.transport.vic.gov.au/dataset/3f4e292e-7f8a-4ffe-831f-1953be0fe448/resource/8af7737c-5c9e-4022-aa98-911aa04370a7/download/gtfs.zip
- Data licence: CC BY 4.0
- Declared outbound hosts: opendata.transport.vic.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The CKAN catalogue provides the ZIP size. Read the central directory and
the requested nested google_transit.zip using bounded byte ranges into
a temporary sparse file. Modes 1, 2 and 3 cover regional trains, metro
trains and trams. These downloads were about 40, 24 and 34 MB respectively
when checked. Reject short ranges, corrupt archives and missing tables.
Files are temporary. There is no paging.

The earliest start and latest end in calendar.txt supply latest_data.
Each service can have narrower coverage. Reject expired and future
snapshots. Apply calendar_dates.txt additions and removals to weekly flags.
Tram exceptions can be header-only. Exclude pickup type 1 and terminal
stops, even when pickup is permitted there. Fixture rows include the
boarding and last calls of two trips per mode.

Code 2 covers unmatched filters, no scheduled pickups and dates outside
coverage. Codes 4 and 5 indicate a block or unavailable service. Code 6
indicates invalid or stale data. Run scripts/test_contract.py offline and
scripts/smoke_test.py for fixture and live checks with Python 3.
