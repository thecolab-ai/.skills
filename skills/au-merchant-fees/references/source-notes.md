# Source notes

- Primary owner: Reserve Bank of Australia
- Primary source: https://www.rba.gov.au/statistics/tables/csv/c3-data.csv
- Data licence: [RBA Financial Data terms, section 5](https://www.rba.gov.au/copyright/)
- Declared outbound hosts: www.rba.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

One public CSV, allowed by robots.txt on the verification date. The
first 33 series are total fees. The remaining columns cover components
outside scope. Check identifiers, titles, RBA source, original basis,
units, frequency and shared publication date. Its header cell is blank.
The width is 63 fields through June 2020 and 70 thereafter.

Require sequential quarter ends from March 2003. Reject a release dated in the future in Australia/Sydney, and a
last quarter more than 92 days behind publication. These are local
checks. Track availability separately per series, including the later
start of domestic device-present eftpos in June 2021.

The fixture keeps five quarters and the total fee metadata with
whitespace normalised. Tests pad the other columns and synthesize the
intervening quarters. Source: RBA 2026. Run scripts/test_contract.py
offline and scripts/smoke_test.py for fixtures and a live read. Exit
2 means invalid or unavailable selection, 3 missing time zone data,
4 blocked or limited, 5 network failure and 6 unverifiable data.

Warn when publication is more than 110 days ago in Sydney.
