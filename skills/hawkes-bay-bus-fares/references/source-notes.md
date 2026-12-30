# Source notes

- Primary owner: Hawke's Bay Regional Council
- Primary source: https://www.gobay.co.nz/information/tickets-and-fares
- Data licence: Council copyright, no general reuse licence found
- Declared outbound hosts: www.gobay.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET reads the site banners and fare accordions. The heading date
is when the published schedule starts. Reject future dates and warn for schedules older than 366 days given the stated annual review. A second start
date or changed table headers need review. Skip individually unreadable rows and ambiguous duplicates. Preserve both zones and
payment headers together with the separate transfer and off-peak
conditions. No cache. The fixture keeps the fare table structure
and values with synthetic surrounding text and an old-price decoy.

Exit 2 for invalid input or no match, 4 for blocks or rate limits,
5 for upstream failure and 6 for unverifiable fares.
