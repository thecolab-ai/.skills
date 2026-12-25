# Public timetable

One GET to https://first-aid.redcross.org.nz/book-course/ reads the selector
labels. A query with course and region reads a timetable. Both selector
codes must be present and echoed as selected. Each venue has one table.
“More dates and times” reveals additional rows in that table. There is
no independent published total. The capacity cells are initially empty.
Do not query cart, availability or login endpoints.

JSON returns results and meta. The total counts all options or all session
rows on the response. The latest_data field is the last listed start date.
No publication timestamp or refresh schedule is specified. The undated
selectors include combinations with no dates. The page then says "no results
for the given date" without naming the region, so the command exits 6.

The fixture trims a Wellington Region page to one Kapiti listing. It omits
course content, links, identifiers and unrelated markup.

- Authentication: none
- Last verified: 2026-12-23
