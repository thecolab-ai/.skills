# Source notes

- Primary owner: Building Commission NSW
- Primary source: https://www.nsw.gov.au/business-and-economy/licences-and-credentials/building-and-trade-licences-and-registrations/assessment-process-and-time-frames/fees-for-licences-and-certificates
- Data licence: CC BY 4.0 with exceptions in SKILL.md
- Declared outbound hosts: www.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Each schedule is one public page. Check the July to June heading against the
current NSW financial year and warn on expired schedules. The Commission says fees may increase annually
with CPI. latest_data is the page modification date. Read all tables before
matching. Counts refer to fee items, grouping components with their total.
The fixtures retain selected sections and rows from both NSW schedules.
JSON uses scripts/provenance.py. Invalid input or no match exits 2, missing
timezone 3, blocked requests 4, network failures 5 and changed or future
schedules 6. A damaged item is reported with its table and row number.

The NSW Government’s robots.txt excludes /search/ and /search? paths, which this lookup does not use.
