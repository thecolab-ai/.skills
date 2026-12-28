# Source notes

- Primary owner: Clean Energy Regulator
- Primary source: https://cer.gov.au/markets/reports-and-data/large-scale-renewable-energy-data
- Data licence: Creative Commons Attribution 4.0 International
- Declared outbound hosts: cer.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The one monthly page embeds three full raw-data arrays in data-vis-wrapper
elements. The displayed table paginates locally. The accredited array is
the page's approved table. On 30 November 2026 its 189 distinct codes
included two unresolved name cells. These appear in `unnamed_codes`
and have a null `name`. The national `approved_count` and `approved_mw`
come directly from the page summary, regardless of filters. Check the row
count and sum of installed MW against the summary at its published precision.
Require its date to agree with the page date and reject future dates. Warn after 75 days UTC. The committed table has a month field and a trailing space on its
state heading. Probable projects have no individual date.

`total` and `totals_by_stage` count readable rows before filtering.
`complete` requires all tables to be read without skipped rows. For a name
search it also requires every otherwise eligible project to have a known name.
CER cautions that public
announcements can be incomplete. Only approvals have a separate count.
The fixture trims the three arrays and adjusts the approval summary
count and MW for the remaining row. Credit CER under the terms linked
in SKILL.md.

CER robots.txt excludes search URLs. These lookups read published data directly.

An explicit empty array reports no listings for that stage with a warning. Missing tables and conflicting CSV sizes fail. The approval count must match the source. If some capacities are unreadable, the known MW must still fit within the published total.
