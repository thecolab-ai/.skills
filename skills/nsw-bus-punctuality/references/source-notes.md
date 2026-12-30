# Source notes

- Primary owner: Transport for NSW
- Primary source: https://opendata.transport.nsw.gov.au/data/api/3/action/package_show?id=buses-on-time-running
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: opendata.transport.nsw.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Resolve the selected workbook from the public CKAN resource ID on each
request. The filename changes as new months are published. Require an
exact byte count, a single worksheet and the standard Excel date system.
Use last_modified as a file date as printed, without assuming an offset.
The last reporting month supplies latest_data and a gap over two months
from the current Sydney month triggers a warning.

Read calendar year blocks from January 2023 in each workbook. Earlier
sheets or columns with other arrangements, surveys and definitions are
outside scope. Require a continuous monthly series. Resolve physical Excel
coordinates including blank months and multiply the numeric fractions by
100 for percentages. No pagination or averaging. Preserve the published
contract codes, including SBSC006 and the star on Newcastle Transport.

The fixture selects cells from the outer workbook published 15 December
2026, preserving cell references and resolving shared strings. The offline
tests build a miniature workbook and check overlapping contracts, blank
cells, asterisk notes and format changes. Smoke checks read one live file.

Transport for NSW robots.txt excludes /search/ and /search? and permits the direct dataset requests used here.
