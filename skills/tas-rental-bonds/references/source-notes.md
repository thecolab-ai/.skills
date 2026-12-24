# Source notes

- Primary owner: Department of Justice (Tasmania)
- Primary source: https://data.gov.au/data/organization/department-of-justice-tasmania
- Data licence: Creative Commons Attribution 4.0, Department of Justice (Tasmania)
- Declared outbound hosts: data.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

[Tasmanian Consumer Affairs](https://consumeraffairs.tas.gov.au/topics/housing/renting/bonds/rental-bond-statistics) directs users to monthly Rental Bond and Rental Data files. Search the department's CKAN packages, require the full result count and select by resource title. Dataset titles and URL slugs can refer to different financial years. Check the resource licence and every populated Active Bonds lodgement date against the request.

The first sheet labels weekly rent and bond amount separately. Excel dates use the 1900 system. Ignore fractional days, activation dates, tenancy lengths and empty trailing rows. Format amounts to cents only within spreadsheet floating point tolerance. The fixture retains relevant fields from three August 2026 rows, omitting time fractions. Confirmed July also has whitespace after the sheet heading. Older legacy XLS formats are unsupported.

December 2025 row 194 pairs West Launceston 7250 with New South Wales. The fixture also includes this row and one 7000 row from that month, trimmed like the August examples. Keep any conflicting state wording with the affected result. Count discrepancies across the sheet before filtering.
