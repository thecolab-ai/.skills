# Source notes

- Primary owner: Western Australian Government
- Primary source: https://www.transperth.wa.gov.au/TimetablePDFs/GoogleTransit/Production/google_transit.zip
- Data licence: Spatial Data Access licence
- Declared outbound hosts: www.transperth.wa.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

This data is available free of charge from www.transperth.wa.gov.au.
Each command reads the full GTFS ZIP (about 28 MB when checked).
There is no paging. Downloads can take over a minute. Only the boarding
points are returned. The stops.txt header includes spaces after commas.
The jetty fixture preserves these spaces and two trips from the download.

The calendar's earliest start and latest end supply latest_data. Individual
services can have narrower coverage. Reject expired and future snapshots.
Apply calendar_dates.txt exceptions after weekly flags. Exclude pickup
type 1 and terminal stops. Timepoint 0 means approximate.

Code 2 covers unmatched filters, no scheduled pickups and dates outside
coverage. Codes 4 and 5 indicate a block or unavailable service. Code 6
indicates invalid or stale data. Run scripts/test_contract.py offline and
scripts/smoke_test.py for fixture and live checks with Python 3.
