# Source notes

- Primary owner: Ergon Energy Retail
- Primary source: https://www.ergon.com.au/retail/residential/tariffs-and-prices/residential-tariffs
- Data licence: Unknown; verify the source's reuse terms
- Declared outbound hosts: www.ergon.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public page has current and previous pricing tables. Require both
current headings to agree and both GST statements to match. Read all
primary and economy rows before filtering. Report unreadable rows as partial. The one-year warning
from the stated start is a local safeguard. No end date is inferred.
Queensland uses AEST throughout the year.

The fixture uses the table layout with synthetic prices. Exit 2 for
invalid input, 4 for blocks or rate limits, 5 for unavailable and 6 for
a changed table or incomplete response. Future effective dates carry a warning.

Ergon’s robots.txt excludes /api/ but allows the public pages used here.
