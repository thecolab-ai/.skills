# Source notes

- Primary owner: Reserve Bank of Australia
- Primary source: https://www.rba.gov.au/statistics/tables/csv/c1.2-data.csv
- Data licence: RBA Copyright and Disclaimer Notice linked in SKILL.md
- Declared outbound hosts: www.rba.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use C1.2 original personal and commercial series. Match series IDs, titles,
units, source, issuer coverage and frequency. Check consecutive month ends.
The CSV date row immediately above Series ID has no label. Report it as
table_date. Reject dates in the future against
Australia/Sydney and lags over 60 days from final month end to table date.

[Series breaks](https://www.rba.gov.au/statistics/tables/csv/c1.2-series-breaks.csv)
use calendar dates that may be at either end of a month. Preserve every
notice in the month including multiple series and break types. No release
timestamp or independent break count is supplied. Both files must parse.
Source: RBA 2026. Fixtures retain 12 months and three reporting notices
from the files accessed on 23 December 2026.

JSON errors return empty results. Exit 2 for invalid or missing months,
3 for missing zone info, 4 for blocks or rate limits, 5 for fetch errors
and 6 for changed or inconsistent data.

RBA robots.txt excludes search and some asset paths but allows the sources used here.
