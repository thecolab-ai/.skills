# Source notes

- Primary owner: Avalon Airport Pty Ltd
- Primary source: https://avalonairport.com.au/flights/flight-schedule/
- Data licence: Avalon Airport Pty Ltd copyright, see SKILL.md
- Declared outbound hosts: avalonairport.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Use the two Jet tables in page order, validating all six headers. Reject
visible alerts and hidden tables. Allow dates up to a week before local retrieval.
Warn when all matching flights predate today. This cannot
detect an old copy with matching day and month. There is no independent
row count. No separate update time or publication cadence was found.

During verification compressed and uncompressed responses showed
different rolling windows and delay labels. Request identity encoding
consistently. Neither version has guaranteed freshness. Fixtures retain
trimmed table structure and substitute invented flights and times.

Avalon Airport robots.txt asks for at least three seconds between requests, including parking queries.
