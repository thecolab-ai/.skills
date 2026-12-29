# Source notes

- Primary owner: Australian Government Department of Home Affairs
- Primary source: https://immi.homeaffairs.gov.au/visas/working-in-australia/skill-occupation-list
- Data licence: CC BY 3.0 Australia for covered material
- Declared outbound hosts: immi.homeaffairs.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

A single GET contains the JSON array used by the public table-search script
in PageJSONDataHiddenField_Input. The browser paginates locally. Decode the
attribute before parsing JSON. Preserve semicolon-separated list labels,
all visible ANZSCO anchors, and the first authority link in each list item.
Read the authority name from the subheading in the same list item. Ignore
the nested pop-up links. Never follow or execute embedded actions.
Cross-check the semicolon-separated visa labels against the visible list
in visacaveats. Read only the outer list items and check the caveat
link within each item. Lists inside caveat details are separate.
Missing or inconsistent lists leave visa entries unknown with a row warning.
The fixture trims unrelated fields and link attributes from real rows.

Read the day-first pageModified date, comparing against the Australia/Sydney
calendar. No publication cadence or effective period supplied. Even a recent
edit leaves the legal currency of the entries unknown. See SKILL.md for terms.

A miss with skipped rows exits 6. Exit 2 for invalid queries or misses on a complete table, 3 for missing zone data, 4 for
blocked or rate limited requests, 5 for fetch failures and 6 for unverifiable
data. Reject unreadable tables and future edits. Missing authorities are
unknown. Warn by row and title for skipped records including unrecognised code labels.
