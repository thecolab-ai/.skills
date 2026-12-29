# Source notes

- Primary owner: Reserve Bank of Australia
- Primary source: https://www.rba.gov.au/statistics/tables/csv/a6-data-from-1984.csv
- Data licence: RBA Financial Data terms, section 5 (https://www.rba.gov.au/copyright/)
- Declared outbound hosts: www.rba.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [RBA statistical tables](https://www.rba.gov.au/statistics/tables/)
link both CSV files and their workbooks. Robots permits these paths.
One complete file per request, no pagination.

- [A6 workbook notes](https://www.rba.gov.au/statistics/tables/xls/a06hist.xlsx)
  and observation dates show the last Wednesday through June 2008,
  then month-end. One dollar ends April 1984, two dollars May 1988
  and one hundred starts March 1984. Allow for independent rounding
  to millions when checking the published total.
- [A7 CSV](https://www.rba.gov.au/statistics/tables/csv/a7-data.csv)
  and [workbook notes](https://www.rba.gov.au/statistics/tables/xls/a07hist.xlsx)
  specify quarter-end dates, quarterly counts and annual PPM.
  The September 2026 publication ends in March 2026.

Check release age in Australia/Sydney. Reject future dates or a gap over 24 or 190 days
respectively from the last observation to publication. Check IDs, titles,
descriptions, units, calendar and totals. Report gaps and ambiguous periods.

Source: RBA 2026. Fixtures retain headers and five rows from each CSV.
Offline tests insert synthetic intervening periods. Run scripts/test_contract.py
offline and scripts/smoke_test.py for one live A6 lookup. Exit 2 means invalid
input, 3 missing time zone data, 4 blocked or limited, 5 network failure,
6 unverifiable data.

Warn after 45 days for A6 or 120 days for A7, using Sydney dates.
