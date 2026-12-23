# Source notes

- Primary owner: National Road Safety Data Hub
- Primary source: https://datahub.roadsafety.gov.au/reporting/monthly-road-deaths
- Data licence: © Commonwealth of Australia, departmental copyright terms linked in SKILL.md
- Declared outbound hosts: datahub.roadsafety.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the three state and territory count tables in the monthly report.
Each request reads the one public HTML page and selects one table by
heading. The rolling table also has earlier years. Only the two most
recent periods are compared. Percentage changes and rates are excluded.
The fixtures retain the relevant cells with simplified table markup.

The two national counts must match the sums of all states and territories
before filtering. An explicit zero remains zero. A missing count fails.
There is no pagination. `total` is the returned jurisdiction count.

A release older than 62 days or observation month starting more than
100 days ago is rejected as stale. These are local tolerances for a monthly
series. Invalid input exits 2, access blocks 4, outages 5 and stale or
inconsistent reports 6. Run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` for fixtures and one national lookup.
