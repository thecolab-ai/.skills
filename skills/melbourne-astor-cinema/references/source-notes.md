# Source notes

- Primary owner: The Astor Theatre
- Primary source: https://www.astortheatre.net.au/?feed=astor-calendar
- Data licence: Unknown; verify the source's reuse terms
- Declared outbound hosts: www.astortheatre.net.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use the calendar's local DTSTART with timezone data. Session URL suffixes
can differ from the actual time. DTSTAMP repeats the start in the checked
feed and is unsuitable for freshness. Reject expired feeds, ambiguous DST
times, recurrences, status changes, incomplete events and duplicate links.
The fixture keeps two trimmed sessions from 23 December 2026 for timing
and double-feature checks. No descriptions, images or organiser details.
Run scripts/test_contract.py offline and scripts/smoke_test.py for live verification.
