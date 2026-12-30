# Source notes

- Primary owner: New Zealand Opera
- Primary source: https://nzopera.com/whats-on/
- Data licence: Copyright NZ Opera. No open licence found.
- Declared outbound hosts: nzopera.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-26

One GET of What’s On and optionally a matching /opera/{slug}/ link.
Use individual sidebar dates, even when outside the headline range.
For example, at verification Fee Fi Fo Fum advertised 7–21 March 2027
but also listed 3 April in Christchurch. Retain the source time string.
A shared city heading covers successive outdoor concert blocks. Check
the weekday when using the index year. Only single-year runs supported.
Use the first stated running time and language from the sidebar.
Toiere 2027 uses a second duration heading for an acknowledgement.
No page update timestamp, refresh cadence or pagination observed.
Trimmed fixture covers an index card and its first venue.

Exit 2 indicates bad arguments or no matching slug, 4 blocked or rate
limited, 5 unavailable and 6 changed or unverifiable data.

NZ Opera’s robots.txt excludes /search/ but allows the listings and production pages.

A single empty production grid returns a warning that performance dates are unknown. Missing or incomplete grids exit 6. A missed slug on a populated index exits 2.
