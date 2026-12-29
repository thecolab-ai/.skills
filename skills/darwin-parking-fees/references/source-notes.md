# Source notes

- Primary owner: City of Darwin
- Primary source: https://www.darwin.nt.gov.au/resident-services/parking
- Data licence: City of Darwin. No open licence identified.
- Declared outbound hosts: www.darwin.nt.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET of the selected undated fee table. No refresh schedule specified.
The on-street table has one zone per column. Off street, two shared
daily rates precede two multi-storey sections. Their weekday period spans
six price rows and a trailing empty row. Reject changes to these boundaries.
Compare the introduction's advertised totals to the table, including
unreadable rows. Differences flag a partial table even without named skips.
Fixtures retain the tabular facts with abbreviated context, no phone details.
See SKILL.md for attribution.

Exit 2 for invalid input or no match, 4 blocked or rate limited, 5 for fetch
failure and 6 for unverifiable data or no match in a partial table.

The site’s robots.txt excludes /search/ and permits the public pages read here.
