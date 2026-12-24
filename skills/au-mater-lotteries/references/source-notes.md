# Source notes

- Primary owner: Mater Foundation
- Primary source: https://www.materlotteries.com.au/winners
- Data licence: Personal and non-commercial use only
- Declared outbound hosts: www.materlotteries.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET for the selected draw's Winners tab. Check the series
links, draw identifier and prize card count against the tab badge.
Do not use the ticket search. The page has a main winner section,
a bonus section or both. No paging observed.

Older main cards can omit their own date. Use the same draw's header
date there. Confirm a main number against its displayed title attribute
and the series-specific major draw heading. Bonus groups explicitly
label their count. A single Winner label represents one winner.
Missing groups do not establish that no prizes were drawn. Errors
include blocking and changed page structure. The fixture uses synthetic
results in simplified markup without location details.
