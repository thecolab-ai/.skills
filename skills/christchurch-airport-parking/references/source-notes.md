# Source notes

- Primary owner: Christchurch International Airport Limited
- Primary source: https://www.christchurchairport.co.nz/travellers/parking-and-transport/parking-options/drive-up-rates/
- Data licence: © Christchurch International Airport Limited. See SKILL.md for restrictions.
- Declared outbound hosts: www.christchurchairport.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET reads the five tables between the page heading and ticketless
parking guide. There is no paging, price history or update schedule.
Validate headings, column labels, every duration and the distinction
between a fixed charge and an extra-day charge before selecting a park.
A new condition or grid layout requires a fresh check against the page.
Individual unreadable charges are omitted and identified in metadata.
If the selected park has no verified rates the lookup exits 6. The ticketless
guide's payment notes are read from the same page when present.
The trimmed table fixture mirrors the markup with synthetic prices.
