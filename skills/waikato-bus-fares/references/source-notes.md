# Source notes

- Primary owner: Waikato Regional Council
- Primary source: https://www.busit.co.nz/fares/
- Data licence: © Waikato Regional Council. All rights reserved.
- Declared outbound hosts: www.busit.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read one HTML page without caching. No publication date or update frequency
is shown. The footer year does not establish a fare date. The zone map is
an image outside the table and is not interpreted.

Check all three header rows and spans, ordered zone labels, seven fare
values per row, footnotes, the Thames Connector exclusion and cap and
transfer rules before filtering. The fixture trims the table, substitutes
example amounts and rule text, and expands to ten rows in the test.

Exit 2 indicates invalid arguments, 4 blocked access or rate limiting,
5 unavailable upstream and 6 a missing page or changed schema. No partial
table or fallback fares are returned on failure.
