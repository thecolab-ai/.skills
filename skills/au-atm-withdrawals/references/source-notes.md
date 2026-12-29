# Source notes

- Primary owner: Reserve Bank of Australia
- Primary source: https://www.rba.gov.au/statistics/tables/csv/c4.1-data.csv
- Data licence: RBA Financial Data terms, section 5
- Declared outbound hosts: www.rba.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read the full unpaginated CSV. The robots file permits this path.
See [workbook notes](https://www.rba.gov.au/statistics/tables/xls/c04-1-hist.xlsx)
and [series breaks](https://www.rba.gov.au/statistics/tables/csv/c4.1-series-breaks.csv).
Reporting institutions cover transactions with Australian and foreign
cards including prepaid cards. Own-institution withdrawals use the
issuer's ATM or one where it acquires the transaction. An independent
deployer ATM is independently branded and outside financial institution
ownership and operation.

Debit totals start May 1994, own institution January 2002, debit
domestic and overseas January 2003. Component reporting was incomplete
before September 2006. Credit and charge, overseas-issued and national
totals begin March 2008. Independent deployers start May 2018. Omit
balance enquiries. Validate historical widths, series IDs, units,
labels and month ends. The unlabelled date row is publication.
Skip isolated malformed historical dates. Reject a bad final date,
future publication in Australia/Sydney and latest month end over 60 days before publication.

Source: RBA 2026. The fixture retains real headers and six months
with blank lines removed. Tests insert synthetic intervening months.
Run scripts/test_contract.py offline and scripts/smoke_test.py for
fixtures and one live lookup. Exit 2 means invalid input, 3 missing
time zone data, 4 blocked or limited, 5 network failure and 6
unverifiable data.

Warn when publication is more than 50 days ago in Sydney.
