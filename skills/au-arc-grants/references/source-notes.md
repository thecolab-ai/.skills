# Source notes

- Primary owner: Australian Research Council
- Primary source: https://dataportal.arc.gov.au/NCGP/API/grants
- Data licence: ARC copyright statement, CC BY-NC-ND 4.0 with exceptions
- Declared outbound hosts: dataportal.arc.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [search help](https://dataportal.arc.gov.au/NCGP/Web/Grant/Help)
describes the ARC-funded series since 2001 and how the portal handles
missing funding and unaccepted grants. Send the public API filter with
page number and size. Check its echo, counts and IDs. The individual
grant-details resource can have null funding-current even where the search
index reports the announced amount as current. Only the individual record
supplies current fields here. No investigator records are returned.

No publication timestamp is supplied, so latest_data is null. The fixtures
use trimmed response structures with substitute values. scripts/test_contract.py
runs offline. scripts/smoke_test.py also checks one record live. Errors
return empty results. A verified search with zero grants exits 0 with a note.
Exit 2 is for invalid searches, pages beyond the last and rejected
codes, 4 blocked or rate limited, 5 fetch failure and 6 changed data.
