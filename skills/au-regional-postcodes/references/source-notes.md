# Source notes

- Primary owner: Australian Government Department of Home Affairs
- Primary source: https://immi.homeaffairs.gov.au/visas/working-in-australia/skill-occupation-list/regional-postcodes
- Data licence: CC BY 3.0 Australia for covered material
- Declared outbound hosts: immi.homeaffairs.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET, no pagination. Use the attribution and exceptions in SKILL.md.
The page gives no regular publication schedule. Reject missing or future
day-first pageModified dates using the Australia/Sydney calendar. Always
report the page date and leave current legal effect unknown.

Check the two category names in the introduction, column headers, paired rows
and jurisdiction names. Preserve whole-state rules verbatim apart from spacing.
Require every bold numeric range to have its asterisk and preserve the linked
footnote text. Skip unreadable postcode cells, including reversed or
overlapping ranges within a cell. Withhold a dependent whole-state rule
if its category 2 exclusions are missing. Check for overlaps even when
exception markers are damaged. An unconditional whole-territory rule
covers every postcode there. Overlap between categories, broken jurisdiction
pairings or an invalid grant-date footnote invalidate the table.
The optional place list comes from the introduction.

Without a state, show whole-jurisdiction rules separately from numeric hits.
With a state, return the applicable rule subject to address verification.

Exit 2 for invalid input or no matching range or rule, 3 for missing zone data, 4 for
blocked or throttled requests, 5 for fetch errors and 6 for unverifiable data
including a miss on a partial table.
