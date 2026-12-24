# Source notes

- Primary owner: Transport for NSW
- Primary source: https://opendata.transport.nsw.gov.au/data/dataset/c92c0418-8678-4e39-9c34-70be8c35f7ef/resource/c77b83d7-cdcd-4a0e-9b12-fcc159727589/download/all_modes.csv
- Data licence: Creative Commons Attribution
- Declared outbound hosts: opendata.transport.nsw.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read the NRT all_modes.csv identified by the CKAN catalogue. Exclude the
separate legacy download. Check file size, header, continuity of months
and uniqueness by card and mode within each month. The CSV is unsorted.
latest_data is the maximum reported month. Warn after two months of lag.
Repeat the source coverage notes. The known_incomplete flag covers the
documented December 2024 light rail gap and cannot certify other data.

There is no paging. total counts published rows for the selected month
and returned counts matches. Code 2 covers unmatched filters, 4 and 5
indicate a block or unavailable service and 6 indicates unverified data.
Run scripts/test_contract.py offline and scripts/smoke_test.py for fixture
and live checks with Python 3.
