# Source notes

- Primary owner: Reserve Bank of Australia
- Primary source: https://www.rba.gov.au/statistics/tables/csv/f2-data.csv
- Data licence: RBA Copyright and Disclaimer Notice linked in SKILL.md
- Declared outbound hosts: www.rba.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

[Daily workbook notes](https://www.rba.gov.au/statistics/tables/xls/f02d.xlsx)
describe RBA assessments of closing yields. The [monthly notes](https://www.rba.gov.au/statistics/tables/xls/f02hist.xlsx)
specify averaging daily closes. Use the linked CSVs at runtime and check
the table ID, ordered series IDs, titles, maturity descriptions, units,
frequency, original basis, source and publication dates. The CSV omits
trailing blanks. Some rows have only a date. Source: RBA 2026. Fixtures
retain selected rows from the December releases including sparse history.

The RBA [publishes daily F2 weekly on Fridays](https://www.rba.gov.au/statistics/tables/frequency-statistical-releases.html)
and generally [moves holiday releases to the next business day](https://www.rba.gov.au/schedules-events/).
Warn after 18 calendar days since publication for F2 and 45 for F2.1. The last row must be
within 7 or 20 days of publication respectively.
These checks cannot establish whether a newer file exists. Exit 2 for
invalid inputs, missing periods or entirely empty observations, 3 for
missing zone data, 4 for blocks or rate limits, 5 for fetch failures
and 6 for unverifiable files, including a final row with no yields when
no period was requested. JSON errors have empty results.

RBA robots.txt excludes search and some asset paths but allows the sources used here.
