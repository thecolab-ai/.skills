# Source notes

- Primary owner: Adelaide Metro
- Primary source: https://gtfs.adelaidemetro.com.au/v1/static/latest/google_transit.zip
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: gtfs.adelaidemetro.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use the [official feed directory](https://gtfs.adelaidemetro.com.au/) for
endpoint discovery. The single static archive has no paging. The CLI reads
boarding points only, joins stop times to trips and routes, and applies
calendar additions and removals after the weekly schedule. Each result set
contains all matches. `latest_data` is the published feed validity interval,
not the download date or a prediction of service stability. No fixed refresh
cadence assumed. Version 1734 supplied the trimmed Belair fixture.
Most trips mark the terminal call as pickup type 0. Exclude the highest
stop sequence of each trip even when that flag allows boarding.

Unknown stops and dates outside coverage return code 2. So does a known stop
with no scheduled pickups that day in a fully read timetable. An unreadable stop
record that could match the request returns 6.
Missing time zone data returns 3. Access blocks and transport failures return
4 and 5 respectively. Expired archives, unsupported frequency schedules and
invalid tables return 6.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for fixture
and live checks using Python 3. The latter downloads one archive.

The GTFS host returned HTTP 403 for robots.txt, so crawler rules are unknown.
