# Northport source notes

[Northport Ltd](https://northport.co.nz/inportpage/allshippingmovements)
publishes the All Harbour Vessels schedule. Last verified: 2026-12-27

Authentication: none

The tables contain all rows in the HTML. The 25-row page size controls
browser display. Read both full tables before filtering, including any
rows beyond 25. Reject unexpected paging, a missing section, new columns,
or duplicate calls. Skip individual malformed calls, including mismatches
between visible times and datetime attributes. Report each affected
section, row number, available vessel name and reason. If a missing cell
shifts the arrival time into the vessel column, leave the name null.
A miss in a section with skipped rows is unknown (exit 6).

Two leading columns are blank. ETA is required. ETD can be blank.
A blank table cannot establish
that no vessels are listed. Report verified calls from the other table
with a warning. A miss exits 6 if the search includes a blank section.
Searching only the populated section can still establish a filter miss there.
The fixture uses trimmed table markup with substitute vessel data.

Freshness and update cadence are unknown. The CLI flags selected
departures dated more than one calendar day before the NZ retrieval date. These
are coarse checks given the time zone uncertainty described in SKILL.md.
No local caching.

Exit 2 indicates invalid input or no match in a populated section, 4 blocked or rate limited, 5
network failure and 6 changed or inconsistent schedule.

Northport’s robots.txt excludes /search/ but allows the shipping movements page.
