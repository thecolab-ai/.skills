# Source notes

- Primary owner: Reserve Bank of Australia
- Primary source: https://www.rba.gov.au/statistics/tables/csv/i2-data.csv
- Data licence: RBA Financial Data terms, section 5
- Declared outbound hosts: www.rba.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23
The [statistical tables](https://www.rba.gov.au/statistics/tables/) list I2
as one monthly download. [Section 5](https://www.rba.gov.au/copyright/)
governs reuse. See the [I2 workbook](https://www.rba.gov.au/statistics/tables/xls/i02hist.xlsx)
for methodology. Use the common financial year base in the CSV units.
It may change when the index is rebased.

Require consecutive month ends from July 1982. The CLI expects the
previous month, except for releases from 15 December to year end, when
it expects December. The [December 2026 release](https://www.rba.gov.au/statistics/frequency/commodity-prices/2026/icp-1226.html)
appeared on 18 December. Ignore trailing dates without observations.
Reject future publication dates on the
Sydney calendar. These are local checks allowing for the summer break.
An incorrect column count makes a month unusable. A damaged individual
value leaves other indexes available.

Run scripts/test_contract.py offline and scripts/smoke_test.py for fixture
checks and a live read. The transition test uses synthetic publication
and base dates to exercise the 2009 change in column count. JSON uses
scripts/provenance.py. Exit 2 means invalid input or unavailable month,
3 missing time zone data, 4 blocked or rate limited, 5 upstream failure
and 6 changed or unverifiable data.

RBA robots.txt excludes search and some asset paths but allows the sources used here.

Warn when publication is more than 50 days ago in Sydney.
