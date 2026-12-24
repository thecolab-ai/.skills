# Source notes

- Primary owner: AFLW Stats
- Primary source: https://aflwstats.com.au/matches
- Data licence: No open reuse licence identified.
- Declared outbound hosts: aflwstats.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Use one public GET with the season selector's select_season parameter.
No cache or known update cadence. Confirm the h1 season and year and
check both match links. Keep the published round grouping, including
the nonsequential rounds in season 6.

Verify total points against goals and behinds. The two winner badges
must agree with the score margin and club. On ties a mobile badge can
show the away nickname followed by “by 0”. Return the explicit Match
drawn text only when totals agree. Fixtures use trimmed card markup
with substitute match IDs and illustrative scores.
