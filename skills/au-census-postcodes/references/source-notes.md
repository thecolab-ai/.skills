# Source notes

- Primary owner: Australian Bureau of Statistics
- Primary source: https://www.abs.gov.au/census/find-census-data/quickstats/2021/POA2000
- Data licence: CC BY 4.0, ABS (see SKILL.md for exceptions)
- Declared outbound hosts: www.abs.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Use the fixed 2021 census cycle and POA geography. Verify the page metadata,
title, All persons scope, every summary label and the rent exclusion before
returning values. The remaining detailed tables are outside this lookup.
The income median is estimated using the Survey of Income and Housing.

The fixture trims POA2000 to metadata, headings, summaries and the rent note.
Live checks included POA0800 (NT), POA2611 (cross-border) and POA3000 (Vic).
A bad code or 404 exits 2, access limits 4, network failures 5 and changed or
incomplete summaries 6. Do not interpret absence as a count of zero.
