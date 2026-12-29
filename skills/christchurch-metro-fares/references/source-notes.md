# Source notes

- Primary owner: Metro Christchurch
- Primary source: https://www.metroinfo.co.nz/payments-and-fares/fares/
- Data licence: Metro copyright. Personal, informational and non-commercial use only unless written permission is granted.
- Declared outbound hosts: www.metroinfo.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The public page has two single-page tables. Fetch them without caching.
The optional second GET uses only a local news path with a date matching
the link label. No published refresh cadence. Totals cover the returned
tables. Check prices as strings to preserve precision. Isolate bad rows
and withhold both sides of duplicate groups. Skip hidden or struck prices
and check which cell spans columns. Reject redirects, unrecognised headers,
row spans and tables with no verifiable rows.

The section following the caps supplies `concession_notes` about multiple
concessions. The linked news item also describes earlier transfer changes.
Keep `transfer_notes` separate from the planned fare date.

The [fare review](https://www.metroinfo.co.nz/news/greater-christchurch-metro-bus-and-ferry-fares-to-increase-on-15-february-2027/)
labels publication as 8 December 2026 and mentions a 9 December decision.
Use the publication label for latest_data on announced results. The
planned date, 15 February 2027 at verification, must agree across the
link, title and text. Recheck the parser if that notice persists at
transition or the zoned format replaces the old table. Fixtures trim
the markup and substitute amounts, dates and prose.

Exit 2 indicates bad arguments or no linked announcement, 3 missing time
zone, 4 blocked or rate limited, 5 unavailable, and 6 changed, stale or
incomplete source. Copyright at https://www.metroinfo.co.nz/copyright-2/.
