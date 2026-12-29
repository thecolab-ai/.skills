# Source notes

- Primary owner: Orana Wildlife Park
- Primary source: https://www.oranawildlifepark.co.nz/animal-presentations/
- Data licence: No open licence identified
- Declared outbound hosts: www.oranawildlifepark.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public page, no paging. Reject redirects. Read all rotating site
announcement slides, including those waiting to appear. Keep the published
week even when a closure is posted. The notices take precedence over it.

The Astro timetable supplies weekStart and lists
by weekday. latest_data means the Monday of the published week. The revision
timestamp is unknown. Warn on a past week. Require a nonfuture Monday and matching weekday,
day and month headers. Use the footer for regular hours and the December 25
exception. Daylight saving follows Pacific/Auckland.

Return a row only when the weekday data and corresponding grid cell agree on
the time and activity. Compare activity names without accents, quote or dash
variations and retain the displayed spelling. Check the literal trailing
asterisk separately so that text normalisation cannot change a hand feed flag.
`total` counts structured weekday entries, excluding general examples.
`skipped_count` counts issues, which can include a time row and its affected
cells. The fixture trims a real week to two times.

Exit 2 on invalid input, 4 on block or rate limit, 5 on fetch failure and 6
for unverifiable common fields, a future week or unreadable entries with no confirmed presentations.
The week of 21 December 2026 has an empty Friday list and blank Friday cells.
Seven empty weekday lists with an intact blank grid return no listed presentations.
