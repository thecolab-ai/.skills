# Source notes

- Primary owner: The ToolShed
- Primary source: https://www.thetoolshed.co.nz/page/12/the-toolshed-store-locations
- Data licence: Personal use only, see SKILL.md.
- Declared outbound hosts: www.thetoolshed.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET reads the national and provincial holiday table. Section headings
supply the year. Only names highlighted red within provincial rows denote
the specific closures in the provincial notice. Store hours within national
labels stay in the full label. No map or weekly branch schedule is queried.

Check the parsed row count against the table and compare highlighted names
visually. The site gives no independent annual total. Reject incomplete markup,
changed provincial highlighting and wholly expired schedules. The fixture
keeps trimmed table structure and uses synthetic branches, dates and hours.
