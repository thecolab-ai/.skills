# Source notes

- Primary owner: Reserve Bank of Australia
- Primary source: https://www.rba.gov.au/statistics/tables/csv/a4-data.csv
- Data licence: RBA Financial Data terms, section 5
- Declared outbound hosts: www.rba.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read five month-end series from one unpaginated CSV. Robots permits
the path. The file mixes stocks with period flows, which are outside
scope. Verify the series IDs, titles, units and publication date.
Require the
previous month's observation relative to the publication date.

The verified file uses calendar ends through July 2014, then last
weekdays with two pre-Easter March exceptions in 2018 and 2024.
Recheck future holiday changes at source. USD observations before
July 1976 are absent and can lack a final delimiter. Keep the printed
AUD total within a rounding difference of two million, as in March
1986. Withhold conflicting AUD figures when the difference exceeds that.

The [A4 workbook notes](https://www.rba.gov.au/statistics/tables/xls/a04hist.xlsx)
explain changes to Other. It included US dollar swap facility values
before June 2009. In January 2015 Asian Bond Fund holdings and some
derivatives moved from FX to Other. Other also covers specified IMF
trust loans from 2015 and additional trust accounts from October 2022.
The [monthly release](https://www.rba.gov.au/statistics/frequency/reserve-assets.html)
explains valuation and accounting differences.

The fixture retains headers and seven rows. Tests fill intervening months
synthetically. Run scripts/test_contract.py offline and scripts/smoke_test.py
for a live check. Exit 2 means invalid input, 3 missing time zone data,
4 blocked or rate limited, 5 fetch failure and 6 unverifiable data.

Warn when publication is more than 50 days ago in Sydney.
