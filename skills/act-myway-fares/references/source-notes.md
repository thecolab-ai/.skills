# Transport Canberra fare schedule

- Primary source: https://www.transport.act.gov.au/tickets-and-myway/fares
- Authentication: none
- Last verified: 2026-12-27

One GET reads the server-rendered fare sections and shared conditions. No transfer or cap calculation. Preserve each heading and the order of the printed lines, with markup removed and whitespace normalised. The fixture models the page structure with invented prices and shortened text because copyright restricts reuse.

Check the page generation stamp in Canberra against the UTC clock, warning after 24 hours and allowing five minutes of clock skew. The modification date is distinct from the schedule start. Check the dated financial year for the tertiary cap against both occurrences of the condition and stop outside that period. Check that the transition notice remains with the listed default charge for each MyWay+ passenger category. A revised policy may require a parser update.

Transport Canberra robots.txt excludes /search and requests 20 seconds between page requests.
