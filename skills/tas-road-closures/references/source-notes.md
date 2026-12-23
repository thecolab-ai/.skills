# Source notes

- Primary owner: Tasmania Police
- Primary source: https://www.police.tas.gov.au/community-alerts/
- Declared outbound hosts: www.police.tas.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The Current Road Conditions & Closures section has one accordion with
all entries in the page HTML. `meta.listed` counts notices before filtering,
`returned` counts matches and `latest_data` is Last Updated for the board.
`reviewed` is the police review date for each record. No fixed refresh
interval is stated. Authority is optional. Do not repair spelling or
treat the free-text opening note as a date.

A missing or empty list, pagination, changed required fields, or an update
outside today's Tasmania date fails with exit 6. This can temporarily
exclude the preceding day around midnight. Exit 2 means invalid input
or no text match, 3 missing timezone data, 4 blocked and 5 network failure.
The fixture follows the page structure with substitute examples.
Department of Police, Fire & Emergency Management copyright.
