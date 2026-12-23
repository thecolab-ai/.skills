# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/explore/dataset/traffic-management-key-corridor-monthly-performance-report/
- Data licence: CC BY 4.0
- Declared outbound hosts: data.brisbane.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read the route directory and a bounded monthly /records query. With no
month specified, order by year and month descending and read one extra
record to check the month boundary. Each route ID must appear exactly
once in the selected month. Filter locally after joining by site_id.
The fixture trims both sources to three matching sites and adjusts counts.

latest_data refers to the selected report month. The directory is a
separate reference table with no per-route effective dates. The same
labels are used for historical queries. Paging completeness applies to
one month's report. Missing measures remain null. An invalid query or
no match exits 2, blocking or rate limits 4, network failures 5 and an
incomplete or changed report 6.
