# Source notes

- Primary owner: Encounter Maria Island
- Primary source: https://encountermaria.com.au/timetable-pricing-luggage-check/
- Declared outbound hosts: encountermaria.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One unpaginated HTML page per command. The alternative page is https://encountermaria.com.au/fares/.
Both expose Open Graph page identity and article modification time with an offset.
No refresh interval or guaranteed validity period is given. Keep the warning in responses.

Each season has two destination groups with four summer or three winter departures each.
The fares page has two return ticket groups, each with five named categories.
Reject missing categories, unknown destinations, changed group sizes or absent qualifications.
Invalid input exits 2, access refusals and rate limits 4, fetch failures 5 and unexpected pages 6.
The tests use invented values in trimmed page structures to avoid distributing operator content.
See section 11 of https://encountermaria.com.au/terms-and-conditions/ for reuse restrictions.

Encounter Maria Island robots.txt excludes /search/, which this lookup avoids.
