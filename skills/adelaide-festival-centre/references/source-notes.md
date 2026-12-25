# Source notes

- Primary owner: Adelaide Festival Centre
- Primary source: https://www.adelaidefestivalcentre.com.au/whats-on
- Data licence: Non-commercial private or internal use under the copyright policy linked in SKILL.md.
- Declared outbound hosts: www.adelaidefestivalcentre.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Check the keyword echoed by the form and the server's visible range,
total, next link and article count. Cards encode programme dates in
YY-MM-DD format for this century. Retain the aria labels for access badges.

On show pages read the timeOptions JSON without executing JavaScript.
Match every day to the date selector and all starts to the show count.
There is no independent update timestamp. The fixture models the trimmed
HTML structure with synthetic text, dates and identifiers under the site's
reuse restrictions.

A search exits 0 with no results only when the page shows its own "No results were found"
notice and the visible keyword box holds the keyword asked. Exit 2 covers invalid filters, or out-of-range pages, 3 missing
time zone data, 4 blocked or rate limited, 5 unavailable and 6 changed or
incomplete pages, including a show page without a performance selector.
