# Source notes

- Primary owner: NSW Architects Registration Board
- Primary source: https://www.architects.nsw.gov.au/architects-register
- Data licence: NSW Architects Registration Board copyright. Personal purposes only without permission.
- Declared outbound hosts: www.architects.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public forms on /architects-register/firms and /architects-register/architects
use GET. Read only the results table, checking the echoed query, headers,
row widths, selected page size, page counter and next offset when present.
An individual registration must match the registration column exactly.

The business table has a sixth unlabelled cell. Omit telephone, insurance
indicators and that extra cell. Return the individual profile URL only if
linked, without fetching further details. No update interval is stated.
The fixtures retain trimmed table structures with invented people,
locations and identifiers. The Board restricts non-personal reproduction.

A Board reply that repeats the search and says nothing was found exits 0 with
no results. Invalid input or an unconfirmed further page exits 2, access refusals 4,
network failures 5 and changed or inconsistent data 6. Treat errors
as unknown and consult the Board when a listing appears to be missing.

Board robots.txt excludes /api/. This lookup uses public register forms outside that path.
