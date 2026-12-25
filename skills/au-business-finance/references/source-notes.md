# Source notes

- Primary owner: Reserve Bank of Australia
- Primary source: https://www.rba.gov.au/statistics/tables/csv/d14.1-data.csv
- Data licence: RBA Financial Data terms, section 5
- Declared outbound hosts: www.rba.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

One unpaginated CSV, permitted by robots.txt. Validate the order,
labels, series IDs, units, source and dates. The large-business
series DLBOLIO and DLBOLIS are unpublished. The former has an
interior blank while the latter is last and lacks a trailing delimiter.
Keep both as null. Reject publication in the future
in Australia/Sydney, an unreadable final date or over 60 days between
latest month end and publication. Isolate historical gaps and malformed
values. Reporting breaks can affect comparisons.

[Workbook notes](https://www.rba.gov.au/statistics/tables/xls/d14-1-hist.xlsx)
describe size definitions. Before April 2023 turnover of AUD 50 million
or more meant large, with lower turnover split by lender exposure
below AUD 1 million (small) or at least that amount (medium). From
April 2023 to May 2024 institutions using the internal ratings-based
approach moved to APS 112 and APS 113. Others followed in June 2024.
The April 2023 exclusion change applies to DLBOTTXSF.

The fixture keeps headers and four monthly observations. Offline
tests add synthetic intervening months. Run scripts/test_contract.py
offline or scripts/smoke_test.py for fixture checks and one live file.
Exit 2 means invalid input or no match, 3 missing time zone data,
4 blocked or limited, 5 network failure and 6 unverifiable data.

Warn when publication is more than 50 days ago in Sydney.
