# Source notes

- Primary owner: Cameras Save Lives
- Primary source: https://www.vic.gov.au/fines-location
- Data licence: CC BY 4.0
- Declared outbound hosts: www.vic.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The government listing includes more quarterly workbooks than the
DataVic metadata. Use the latest quarterly XLSX in the fines by camera and
system section, excluding annual and top camera workbooks. Check successive
quarters, link, sheet title, dates and total row. Read cached numeric cells
only. Reconcile system values with site rows where available and system
totals with statewide counts and values. The one-year warning is a local
safeguard. Robots.txt asks for two seconds between requests and excludes the spreadsheet path.

The CC BY 4.0 sample retains two link labels and selected workbook rows
with cell addresses reduced to row numbers. Contract tests use a reduced
workbook with recalculated test totals. The smoke check retrieves the
live quarter. Exit 4 signals an access restriction or rate limit, 5 a
network failure and 6 an unexpected or incomplete release.
