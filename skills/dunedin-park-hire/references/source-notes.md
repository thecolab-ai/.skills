# Source notes

- Primary owner: Dunedin City Council
- Primary source: https://www.dunedin.govt.nz/services/fees-and-charges/parks-and-recreation-facilities
- Data licence: Council terms require a request and source acknowledgement.
- Declared outbound hosts: www.dunedin.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Each CLI call reads a single council page. Only the annual Parks and
Recreation tables are in scope. The unrelated freedom camping penalties on
the facilities page have a different basis. Check the same fee year in each title
and GST header. Warn on older schedules and reject future years. latest_data is the council page update.

Column IDs associate charges with labels. Check section order and headings
to avoid carrying a missing heading's charges into another venue. Retain
full-width concession and tournament notes and the negotiable bond as
conditions. No independent row count is published. A removed standalone
fee may be undetectable. Fixtures trim council table markup to selected
fee cells and their section headings. See [terms](https://www.dunedin.govt.nz/about-this-site).

Exit 2 means invalid input or no match. Exit 4 means blocked or rate limited, 5 network failure, 6 changed or future
schedule or an inconclusive search in partial data.

The 2026/27 headings and charges use “Pavillion” and “Artifical turf”.
Normalise these only for comparisons. For combined word searches, exclude
parenthetical lists of sports from the section name so that a softball
query does not select athletics fields. Reject a changed destination URL.
