# Source notes

- Primary owner: Dunedin City Council
- Primary source: https://www.dunedin.govt.nz/services/parking/where-you-can-park/off-street-car-parking-options
- Data licence: Council copyright. Request use and acknowledge the source.
- Declared outbound hosts: www.dunedin.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public GET, no cache or pagination. Read the selected pair of tables,
including payment methods, the library exception, Pay By Plate wording,
footer notes and the separate exit and holiday paragraphs. A malformed
payment list triggers a note and leaves the verified tables available.
The council supplies five hours rows per group, five fee rows for buildings and
eight for lots. Validate those counts before returning any results. JSON
meta.total counts rows across the two selected tables including skips.
meta.returned counts verified rows. The hours and fees tables each need
at least one readable row. There is no unique car park count.
The trimmed fixture substitutes example streets and fees and retains the
Wall Street blank-cell case. See the [terms](https://www.dunedin.govt.nz/about-this-site)
before using the data.

No fixed refresh schedule found. meta.latest_data is the article's Last
updated date. Reject future dates and warn on pages older than 365 days. As a
freshness guard, require the fee heading to match the July–June year in
Dunedin. This does not confirm that a rate applies to a particular visit.

Exit 2 invalid group, 4 blocked or limited, 5 network
failure, 6 incomplete or out-of-period page. JSON failures include an error
object and empty results.

Dunedin City Council’s robots.txt excludes query strings and internal paths, which this lookup avoids.
