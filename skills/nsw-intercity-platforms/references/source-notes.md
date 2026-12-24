# Source notes

- Primary owner: Transport for NSW
- Primary source: https://opendata.transport.nsw.gov.au/data/api/3/action/package_show?id=intercity-trains-short-platforms
- Data licence: CC BY 4.0
- Declared outbound hosts: opendata.transport.nsw.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Follow the one XLSX resource in the public CKAN catalogue. latest_data
is the calendar date in the workbook filename. The source supplies no
expiry or effective date. Reject future dates in Australia/Sydney.
This is a static reference. Preserve the unknown currency warning.

The workbook has one visible sheet and ten columns. Verify download
size, contiguous rows, cell positions, alignment labels, consistent
counts and uniqueness by PlatformTSN, SetTypeCode and MaxCarsInConsist.
The fixture retains selected rows and reconstructs the worksheet offline.
No paging. total counts rows in the workbook and returned counts matches.

Code 2 covers unmatched filters, 4 and 5 indicate a block or unavailable
service and 6 indicates unverified data. Run scripts/test_contract.py
offline and scripts/smoke_test.py for fixture and live checks with Python 3.
