# Source notes

- Primary owner: ACT Emergency Services Agency
- Primary source: https://esa.act.gov.au/
- Data licence: No open licence identified for the homepage forecast
- Declared outbound hosts: esa.act.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read only the four dated links in the homepage Fire Danger Rating Forecast.
Reject redirected pages. Require at least three consistent date labels to
identify one start date covering Canberra today. Verify each link against its
date, including the weekday after Today. If a delayed block still covers
today, warn and select by the verified date rather than by position. Require matching category text
and link state, plus agreement with the separate today risk display for
the first row. Skip a conflicting row and identify its expected date.
Never fill a missing rating from the adjacent day.
Reject a forecast with a rating outside its dated links. A duplicate
field within a link invalidates that day, even if one copy is blank.
The homepage also lists incidents with unrelated dates. Ignore those.
Australia/Sydney observes the same daylight saving changes as Canberra.

The fixture keeps the dated labels, categories and selectors from 24 to
27 December 2026 in simplified markup. No artwork or guidance is included.
The page has no issue timestamp for this block and no forecast pagination.

Exit 2 indicates invalid arguments, 3 missing time zone data, 4 a blocked
or rate-limited request, 5 a fetch error and 6 an unverifiable forecast.

ESA robots.txt excludes /search/ and /search? but leaves the homepage forecast accessible.
