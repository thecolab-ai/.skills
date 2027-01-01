# Source notes

- Primary owner: Golden Bay Air Limited
- Primary source: https://goldenbayair.co.nz/flights/scheduled-flights
- Data licence: Golden Bay Air Limited copyright. All rights reserved.
- Declared outbound hosts: goldenbayair.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read all four tabs in one public GET. The page has no separate publication
date or announced update cycle. Use each season header for validity.
Warn when a season excludes today's local date. The seven directions have
19, 19, 4, 4, 5, 5 and 4 rows excluding footnotes at verification.
Changed counts, broken table structure or missing conditions fail the lookup.
An isolated invalid flight or fare row is omitted and identified in metadata
across the whole page. Passenger labels come from the public page labels.
meta.total counts route tabs. No paging.

Karamea and Takaka share one physical table. The reverse heading is
inside a spanning cell. A period cell may span two departures. The
fixture trims that markup with substitute dates, values and conditions.
The Wellington ambiguity described in SKILL.md keeps health degraded.
Periods remain source labels and are never expanded to dated flights.
