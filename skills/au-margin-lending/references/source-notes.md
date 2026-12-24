# Source notes

- Primary owner: Reserve Bank of Australia
- Primary source: https://www.rba.gov.au/statistics/tables/csv/d10-data.csv
- Data licence: RBA Financial Data terms, section 5. CC BY 4.0 for covered APRA material.
- Declared outbound hosts: www.rba.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [RBA tables](https://www.rba.gov.au/statistics/tables/) link a single
quarterly CSV. The [D10 workbook](https://www.rba.gov.au/statistics/tables/xls/d10hist.xlsx)
defines margin lending as secured loans to residents to buy financial assets.
Check [RBA section 5](https://www.rba.gov.au/copyright/) and
[APRA reuse terms](https://www.apra.gov.au/copyright).

Require exact column definitions and consecutive quarter ends from June
1999. Until September 2000 only total and protected financing appear.
The last column starts in September 2019. Later rows retain empty fields
for discontinued series. Flag a bad value individually and skip a shifted
row. Reject publication dates in the future in
Sydney. Require the latest quarter to end 1–92 days before publication.
These freshness checks are local safeguards.

Run scripts/test_contract.py offline and scripts/smoke_test.py for a live
read. Fixtures trim the CSV to three quarters plus two at the collection
change, replayed with a synthetic publication date. JSON uses
scripts/provenance.py. Exit 2 means invalid input or unavailable quarter,
3 missing timezone data, 4 blocked or rate limited, 5 fetch failure,
6 unverifiable source.

RBA robots.txt excludes search and some asset paths but allows the sources used here.

Warn when publication is more than 110 days ago in Sydney.
