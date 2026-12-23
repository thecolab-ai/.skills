# Source notes

- Primary owner: Australian Bureau of Statistics
- Primary source: https://www.abs.gov.au/statistics/people/population/national-state-and-territory-population/latest-release
- Data licence: Australian Bureau of Statistics CC BY 4.0 with exceptions
- Declared outbound hosts: www.abs.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The ABS National, state and territory population June 2026 release was
published on 17 December 2026. The fixture retains the date fields and
annual tables with presentation attributes removed. The latest-release URL
moves quarterly. Use the earliest listed next release as a freshness check.

Require the published reference period and annual end date to agree. Check
row labels and columns before matching jurisdictions. Check the three net
counts against the components chart and the underlying pairs of counts.
Their sum must match annual growth to within 50 people because the source
rounds growth to one decimal place in thousands. Only published values are
returned. Skip the Australia row because it also covers Other Territories.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a
fixture check and one live GET. JSON errors have empty results. Exit 2
means invalid input, 3 missing time zone data, 4 blocked or rate limited,
5 network error and 6 changed, incomplete or inconsistent source data.
