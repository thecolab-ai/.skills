# Source notes

- Primary owner: Victorian Department of Transport and Planning
- Primary source: https://opendata.transport.vic.gov.au/dataset/public-transport-operational-performance
- Data licence: CC BY 4.0
- Declared outbound hosts: opendata.transport.vic.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The CKAN package lists monthly summaries and distinct by-line resources.
Use the by-line CSV for the selected mode and verify its published byte
length, header, month continuity and uniqueness by month, operator and line.
There is no paging. Count all rows in that month as total, and matches as
returned. latest_data identifies the latest month in the mode file.
Warn when that month is more than two calendar months behind. Files can
be revised and updated at different times. Preserve nulls and blanks as
unknown. The bus header spells one journey count “moniored”.

Code 2 covers unmatched filters, 4 and 5 indicate a block or unavailable
service and 6 indicates unverified data. Run scripts/test_contract.py
offline and scripts/smoke_test.py for fixture and live checks with Python 3.
