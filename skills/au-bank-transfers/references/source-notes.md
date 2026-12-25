# Source notes

- Primary owner: Reserve Bank of Australia
- Primary source: https://www.rba.gov.au/statistics/tables/csv/c6.1-data.csv
- Data licence: RBA Financial Data terms, section 5
- Declared outbound hosts: www.rba.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [statistical tables](https://www.rba.gov.au/statistics/tables/) link a
single monthly C6.1 file. The [workbook](https://www.rba.gov.au/statistics/tables/xls/c06-1-hist.xlsx)
defines direct entry and NPP coverage. Reuse follows [section 5](https://www.rba.gov.au/copyright/).

Check exact series names, units and IDs. The row between Source and
Series ID has a blank label and carries the publication date. Require
consecutive month ends from January 2002. The file adds columns for
NPP in February 2018 and PayID and PayTo in February 2023. Skip an
unexpected row width or a single damaged value with its month and ID.
Reject future publications or dates
more than 60 days after the latest observation. These limits are local
checks for stale or incomplete files.

Run scripts/test_contract.py offline and scripts/smoke_test.py for a live
read. Fixtures trim the CSV to three recent months plus two at the PayTo
transition, replayed with a synthetic publication date. JSON uses
scripts/provenance.py. Exit 2 means invalid input or unavailable month,
3 missing timezone data, 4 blocked or rate limited, 5 fetch failure,
6 unverifiable source.

RBA robots.txt excludes search and some asset paths but allows the sources used here.

Warn when publication is more than 50 days ago in Sydney.
