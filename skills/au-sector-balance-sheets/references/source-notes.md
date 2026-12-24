# Source notes

- Primary owner: Reserve Bank of Australia
- Primary source: https://www.rba.gov.au/statistics/tables/csv/e1-data.csv
- Data licence: RBA Financial Data terms, section 5 (https://www.rba.gov.au/copyright/) and ABS CC BY 4.0 for covered data
- Declared outbound hosts: www.rba.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

## Interpretation and checks

The [E1 workbook](https://www.rba.gov.au/statistics/tables/xls/e01hist.xlsx)
notes identify ABS 5232.0 for sector balances. Superannuation covers reserves
of life offices and pension funds. Dwelling stock uses ABS 6416 from
September 2011 and earlier RBA estimates. Stocks are at quarter end.

One CSV contains all 23 series. Check Sydney calendar dates, a non-future publication and a latest observation within 100 days of
publication. Ignore date-only future placeholders. Check the quarterly
sequence from June 1988. Household dwelling values, durables, non-financial
and total assets and net worth start in September 1988. Year-ended dwelling
stock growth starts in June 1989.

For totals, allow half a billion dollars per rounded input and output.
Mark inconsistent groups unknown. Preserve unaffected series and report
issues across the file even when the requested period is intact.

The trimmed December 2026 RBA and ABS fixture retains headers, selected
observations and future placeholders. Tests fill intervening periods offline
to exercise continuity. The live workbook cross-check covered 154 quarters,
3,533 values at CSV precision and nine unavailable cells.

RBA robots.txt excludes search and some asset paths but allows the sources used here.

Warn when publication is more than 110 days ago in Sydney.
