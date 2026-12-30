# Source notes

- Primary owner: Freeview Limited
- Primary source: https://freeviewnz.tv/network-status/
- Data licence: Private use only. No redistribution.
- Declared outbound hosts: freeviewnz.tv
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET reads all service panels. Freeview attributes notifications
to information from broadcasters or transmission providers. No refresh
schedule was found. Retrieval timestamps are UTC. The skill does not
test the underlying broadcast or stream.

Each button is matched to its panel by identifier. Both copies of the
service name and status must agree. Paragraphs and list items remain
in source order, including exceptions and historical notes. A missing
or conflicting panel leaves the other verified panels available.

Invalid service names exit 2. Blocking or rate limiting exits 4, connection
failures 5 and an unverifiable page or requested service 6. Respect
`retry_after`. The test fixture contains trimmed markup with placeholders.
The tests use invented messages and reverse panel order to check matching.

If a notice area is empty but both service labels agree, retain the posted
label as a partial result even when every notice area is empty. Report
reception as unknown. Missing or conflicting panels for a requested
service and a board without verified labels exit 6.
