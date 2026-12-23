# Source notes

- Primary owner: EPA Tasmania
- Primary source: https://epa.tas.gov.au/environment/air/monitoring-air-pollution/monitoring-data/real-time-air-quality-data-for-tasmania/all-sites-table
- Data licence: CC BY-SA 4.0
- Declared outbound hosts: epa.tas.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The BLANkET all-sites page has a single unpaged HTML table. The CLI reads
visible station cells and skips HTML comments. It checks column order and
creation time before filtering locally. Counts refer to this table only.
The EPA's “No data” label indicates that the station has not reported in
the last hour. The category is the Tasmanian Department of Health category
as presented on this page. The CLI does not recalculate it.

Run scripts/test_contract.py for deterministic cases and scripts/smoke_test.py
for a single live request with Python 3. Invalid station filters exit 2,
rate limits and blocks 4, network failures 5 and invalid tables 6.
