# Source notes

- Primary owner: Reserve Bank of Australia
- Primary source: https://www.rba.gov.au/statistics/tables/csv/d1-data.csv
- Data licence: RBA Financial Data terms, section 5
- Declared outbound hosts: www.rba.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23
The [statistical tables](https://www.rba.gov.au/statistics/tables/) list D1
as one monthly download. [Section 5](https://www.rba.gov.au/copyright/)
governs reuse. D1 starts in September 1976. The first eleven rows omit
the trailing broad money field. Check the ID, label, description, frequency,
adjustment, unit and source before reading each credit column.

Use the published coverage of each series. Separate owner-occupier and
investor monthly growth starts in February 1990. The RBA adjusted for
unusually large switching between these purposes in mid to late 2015.
The collection changed in July 2019. The newer aggregates including
select financial businesses report monthly growth from August 2019 and
annual growth from July 2020. In April 2023 the RBA revised its treatment
of lending to warehouse trusts to avoid double counting.

Require consecutive calendar month ends through the month before publication.
Reject future publications on the Sydney calendar.
A damaged row width makes that month
unusable. A bad individual value leaves the other rates available.

Run scripts/test_contract.py for offline checks and scripts/smoke_test.py
for fixtures and a live read. The fixtures retain three recent observations
and three at the 2019 transition. The transition test uses a synthetic
publication date. JSON uses scripts/provenance.py. Exit 2 means invalid
input or unavailable month, 3 missing time zone data, 4 blocked or rate
limited, 5 upstream failure and 6 changed or unverifiable data.

RBA robots.txt excludes search and some asset paths but allows the sources used here.

Warn when publication is more than 45 days ago in Sydney.
