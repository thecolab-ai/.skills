# Source notes

- Primary owner: Plumbers, Gasfitters and Drainlayers Board
- Primary source: https://pgdb-api.pgdb.co.nz/v1/Search/PublicRegister
- Data licence: PGDB copyright. No open licence identified.
- Declared outbound hosts: pgdb-api.pgdb.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The public register reads a GET page of up to 20 contacts, using zero-based pageNumber and either name or licenceNumber. The CLI starts at page 1. For a name with an apostrophe it checks the requested spelling on page one and makes one more GET for the alternate spelling or the requested later page. Totals belong to individual searches and may overlap. It checks row count against totalCount and rejects duplicate numbers on a page. An absent result can produce HTTP 204. No content leaves the licence unknown. The source supplies no echoed page number or update time. Recheck the number directly if records change between pages.

The public register's current registration column shows ACTV entries for practitioners. The current licence column includes ACTV, RDYP, RPNT and PEND. The latter is marked pending. The detailed licence panel shows a supervision note when a supervisor is present. Without a supervisor it displays “Inactive pending supervision approval” except for CD, CG, CP, GE53, GE56, GE57 and EMPL. The CLI reproduces that display rule and flags listed conditions without returning their text.

PGDB supplies timestamps without offsets. Preserve the printed calendar dates and flag dates outside the listed period against the Pacific/Auckland calendar. The flag is a date check only. Neither data freshness nor an absence of conditions can be established from the feed.

The fixture uses the public field structure with synthetic identifiers, name and dates. Exit 2 covers invalid searches and pages past the end, 4 blocked requests, 5 network failures and 6 changed or incomplete responses.

HTTP 204 on the first page exits 0 with no contacts listed. HTTP 204 on later pages and blank HTTP 200 replies are errors. Registration and licence status remain unknown.
