# Source notes

- Primary owner: Tasmania Fire Service
- Primary source: https://www.fire.tas.gov.au/fire-danger-rating/drought-sdi-table/
- Data licence: Personal non-commercial viewing only, no redistribution
- Declared outbound hosts: www.fire.tas.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The station bulletin is embedded as a fixed-width PRE block. Verify the
issuer, units, 9am heading, all 84 data lines and column alignment before
filtering. Keep printed station labels including incomplete names. Two
rows can have the same label and different readings. No station IDs appear.

The local date check uses Australia/Hobart with daylight saving. Reject a
report for today before 9am, and warn on yesterday from noon onwards or on earlier tables. Noon
is a local cutoff allowing two hours after the usual update. There is no
separate issue timestamp. Retrieving the report does not verify each sensor.

The Tasmania Fire Service robots.txt excludes /search/, outside this lookup.
