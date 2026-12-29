# Source notes

- Primary owner: Hamilton City Libraries
- Primary source: https://hamiltonlibraries.co.nz/all-events/whats-on
- Data licence: Copyright Hamilton City Libraries. No open licence identified.
- Declared outbound hosts: hamiltonlibraries.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The public directory loads GET /all-events/whats-on/loadmore with when
and offset. Offset zero matched the rendered calendar. Follow nextOffset
only when hasMore agrees with totalResults. Reject repeats, NZ midnight
rollover, changed counts and incomplete results after ten pages. Cards
use an h2 title, h6-styled location and badge and category spans.
Dates and other promotional labels share a style. No refresh schedule
or absolute period appears in the response.

The fixture keeps a trimmed card. Tests add synthetic descriptions in the
line-clamp-3 paragraph. A bad link or heading skips that card and keeps its
position in the offset. Unrecognised content outside cards fails the page.
Errors exit 2 for invalid input or an unmatched filter on a readable list, 4 for access
refusals, 5 for fetch failures and 6 for unverifiable calendars.

An unreadable optional description leaves the card searchable by its other fields.
Warnings identify missing locations, damaged descriptions and skipped cards.
A search with no match on a partial list exits 6. A verified empty list exits 0 with a warning.

On 26 December 2026 the [custom calendar for 25 December](https://hamiltonlibraries.co.nz/all-events/whats-on/loadmore?when=custom&start=2026-12-25&end=2026-12-25&offset=0) returned the saved empty.json reply. Its HTML is a newline, both counts are zero and hasMore is false. Every page must retain its period and offset through redirects.
