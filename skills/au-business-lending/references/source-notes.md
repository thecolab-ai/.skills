# Source notes

- Primary owner: Reserve Bank of Australia
- Primary source: https://www.rba.gov.au/statistics/tables/csv/d14.1-data.csv
- Data licence: RBA Financial Data terms, section 5. CC BY 4.0 for covered APRA material.
- Declared outbound hosts: www.rba.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [RBA tables](https://www.rba.gov.au/statistics/tables/) link a single
monthly CSV. See [D14.1 workbook notes](https://www.rba.gov.au/statistics/tables/xls/d14-1-hist.xlsx),
[RBA section 5](https://www.rba.gov.au/copyright/) and [APRA terms](https://www.apra.gov.au/copyright).

APRA collects returns from banks and registered financial corporations
with at least AUD 2 billion in business credit. Outstanding finance includes
loans, finance leases and bill acceptances and excludes reverse repos.
The table splits ANZSIC construction into three groups. The national
total changes financial sector coverage in April 2023 and is excluded here.
From April 2023 some lenders used updated size definitions under APS 112
and 113. All reporting entities followed those definitions from June 2024.

Check series IDs, titles and units, then consecutive month ends from July
2019. The large-business series DLBOLIO has an empty field and DLBOLIS
an omitted final field. Keep those separate from unexpected blanks.
Flag a bad observation individually and skip a shifted row. Reject future
publications or dates more than 60 days
after the latest observation. These are local safeguards.

Run scripts/test_contract.py offline and scripts/smoke_test.py for a live
read. The fixture retains three months. JSON uses scripts/provenance.py.
Exit 2 means invalid input or unavailable selection, 3 missing time zone
data, 4 blocked or rate limited, 5 fetch failure, 6 unverifiable source.

RBA robots.txt excludes search and some asset paths but allows the sources used here.

Warn when publication is more than 50 days ago in Sydney.
