# Source notes

- Primary owner: Victorian Department of Health
- Primary source: https://www.health.vic.gov.au/private-health-service-establishments/private-hospitals
- Data licence: © State of Victoria. Restricted reuse, see https://www.health.vic.gov.au/copyright
- Declared outbound hosts: www.health.vic.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

For day centres use the [separate contact download](https://www.health.vic.gov.au/private-health-service-establishments/day-procedure-centres).
Resolve the selected Excel link on every request. The page update date
can predate the linked file. Report the workbook's own UTC modification
time and flag files older than 366 days as a conservative safeguard.
No source update schedule is assumed.

Each file contains one visible worksheet. Verify the advertised range,
continuous rows, cell positions, exact headings and complete fields before
filtering. Source postcodes can be numbers or strings. Phone numbers
are text, including 1300 numbers and interstate area codes. The department
does not publish an independent total. The fixture models the two layouts
with synthetic facility details due to the reuse restrictions.

Run scripts/test_contract.py offline and scripts/smoke_test.py live.
A workbook holding only its headings, with a matching range, exits 0 with
no results. Exit 2 covers invalid filters and no matches in a listed directory, 4 blocked access or rate
limits, 5 network failures and 6 changed or unverifiable data.

Allow at least ten seconds between requests as specified in robots.txt.
