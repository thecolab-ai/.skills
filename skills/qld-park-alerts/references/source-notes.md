# Source notes

- Primary owner: State of Queensland
- Primary source: https://parks.qld.gov.au/park-alerts
- Data licence: CC BY 4.0
- Declared outbound hosts: parks.qld.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One request reads the index. The date view provides unique alerts. The
parser joins region and category lists by ID, checks group counts and
cross-checks IDs against the park view. On verification all four views
contained 168 distinct alerts while the headline reported 169. The
fixture trims the lists and adjusts counts to reproduce this disagreement.

The index has no reliable snapshot time. The CLI rejects a newest listing
older than seven days as a precaution. Recent listings cannot guarantee
freshness. Missing fields or inconsistent views exit 6. Blocks exit 4,
network failures 5. The robots.txt request returned HTTP 403, so crawler
directives could not be verified on this network.

Run scripts/test_contract.py offline and scripts/smoke_test.py for fixture
checks plus a single live request. scripts/provenance.py formats JSON.
