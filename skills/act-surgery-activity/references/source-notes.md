# Source notes

- Authentication: none
- Last verified: 2026-12-23

[ACT public hospital elective surgery waiting list activity](https://www.data.act.gov.au/d/re73-d7cs) supplies monthly measures for the [ACT Health Service Data Dashboard](https://www.act.gov.au/directorates-and-agencies/act-health/data-statistics-and-surveys/act-health-service-data-dashboard/elective-surgery-waiting-list-activity). Consult “About the data” there for counting rules.

The CLI checks row count and latest row update against a single bounded Socrata download from www.data.act.gov.au. It checks each published month's hospital and category coverage. Counts retain their source field names as integers. The August 2026 fixture is one month extracted from the ACT Government table.

JSON includes the full table count, returned count, paging completeness and portal update (UTC). Invalid filters, or a month missing from a populated table, exit 2. A verified empty table exits 0 with no results and a note that counts are unknown. Exit codes for failures are missing time zone 3, blocked or rate limited 4, network failure 5 and unverifiable tables 6.

The ACT data portal’s robots.txt asks for one second between requests.
