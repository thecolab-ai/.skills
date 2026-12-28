# Source notes

- Primary owner: Clean Energy Regulator
- Primary source: https://cer.gov.au/markets/reports-and-data/utility-scale-battery-storage-data
- Data licence: Creative Commons Attribution 4.0 International
- Declared outbound hosts: cer.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

CER collects public information including Open Electricity, developer
publications and media reports. Report its own classification. Credit
CER under the terms linked in SKILL.md. The fixture trims both tables.

Read the two data-vis-wrapper raw-data arrays on the single monthly page.
These hold all records before local paging. In December 2026 CER's page
still labelled the data September 2026. Always label the output historical
and reject a future month. Warn after four calendar months. That
limit is a client safeguard. Match project dates against the data month,
preserve source precision and require both capacities.

`totals_by_stage` and `total` count readable records before filtering.
`complete` means both tables were read without skipped rows. CER provides no independent national count
on this page. A site may have separate rows for different stages. Missing
matches in populated stages and unreadable data produce errors.

CER robots.txt excludes search URLs. These lookups read published data directly.

An explicit empty array reports no listings for that stage with a warning. Missing tables and conflicting CSV sizes fail.
