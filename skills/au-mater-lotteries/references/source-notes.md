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
include blocking and changed page structure. The populated fixture uses synthetic
results in simplified markup without location details.

On 26 December 2026, Prize Home 329 and Dollar Dream Ticket 2 omitted
the Winners tab. Each showed the requested draw number, date and terms,
an open draw record, zero sub-draw counts and an empty prize list keyed
to the series and number. The open-draw fixture trims the first reply.
Cars 133 showed Cars 132 in the heading despite an empty prize list for
133. Treat such a mismatch as an error.
