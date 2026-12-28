# ACT scheme source notes

- Primary owner: Exchange for Change
- Primary source: https://actcds.org.au/return-points/
- Data licence: No open licence identified. [Terms](https://actcds.org.au/terms-conditions/)
- Declared outbound hosts: actcds.org.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One HTML directory read. Pair each listing with the embedded map entry
by site ID and verify its name, address prefix and detail link. Return
the fuller map address and marker longitude and latitude when available. Counts and paging refer to this directory before
local filtering. Skip inconsistent records and flag partial coverage.

Only an exact slug lookup also reads that linked article. Verify canonical
URL, post ID, type and address. Match each day or exception to its adjacent
hours, keeping the visible notes and features. No external map requests.
latest_data is the article modification timestamp when supplied. A local
365-day flag describes the age of the page, not operational freshness.

Exit 2 means invalid input or no match. Exit 4 covers blocks and rate
limits, 5 other network failures, 6 changed data or no verifiable match
within a partial directory. The fixture trims a Mitchell listing, marker
and schedule. Offline tests supply a fictional notice.
