# Source notes

- Primary owner: Reserve Bank of Australia
- Primary source: https://www.rba.gov.au/statistics/tables/csv/e2-data.csv
- Data licence: [RBA Financial Data terms, section 5](https://www.rba.gov.au/copyright/) and CC BY 4.0 for covered ABS statistics
- Declared outbound hosts: www.rba.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

[Statistical tables](https://www.rba.gov.au/statistics/tables/) links E2
as a single quarterly CSV. It contains empty lines and date-only placeholders
before and after the observations. Read the full file. Require contiguous
calendar quarter ends and the published column order, sources and units.
Household debt and financial assets relative to income start in June 1988.
Owner-occupier debt starts in March 1990 and the other series in September 1988.

An isolated blank after a series starts leaves its value unknown. Report
its quarter and series ID even for unrelated queries. Requesting that
specific value fails with exit 6. Reject missing columns, malformed numbers,
entirely empty observation quarters or breaks in the quarterly sequence.

Reject inconsistent or future publication dates
and a last observation more than 92 days before publication. These are local
checks using the Sydney calendar. They allow for a quarterly publication lag.

Run scripts/test_contract.py offline and scripts/smoke_test.py for fixture
checks and a live download. The fixtures preserve early and recent CSV rows
from RBA 2026 and ABS with synthetic intervening quarters in the tests.
JSON uses scripts/provenance.py. Exit 2 means invalid input or unavailable
selection, 3 missing time zone data, 4 blocked or rate limited, 5 upstream
failure and 6 changed or unverifiable data.

RBA robots.txt excludes search and some asset paths but allows the sources used here.

Warn when publication is more than 110 days ago in Sydney.
