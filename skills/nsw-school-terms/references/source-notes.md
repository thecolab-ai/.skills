# Source notes

- Primary owner: NSW Department of Education
- Primary source: https://education.nsw.gov.au/schooling/calendars
- Data licence: CC BY 4.0, © State of New South Wales (Department of Education), 2023
- Declared outbound hosts: education.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The [2027 calendar](https://education.nsw.gov.au/schooling/calendars/2027)
supplied the trimmed HTML fixture. Attribution and permitted changes are
described in the [copyright statement](https://education.nsw.gov.au/rights-and-accountability/copyright).

Each annual page publishes both division lists in one response. Read the
visible last update, check each weekday and compare all four terms against
staff dates and five holiday periods before filtering. Keep cross-year
summer dates, including when a year is implicit on the first date. The
department can amend dates during the year. There is no fixed refresh
schedule. Each division is one calendar record. A bad date excludes that
division because attendance, staff days and holidays must agree.

Only a 404 for an annual page in 2028–2030 triggers the
[future calendars lookup](https://education.nsw.gov.au/schooling/calendars/future-and-past-nsw-term-and-vacation-dates).
The 2028 fixture trims that page to one entry. Verify the year heading,
division labels, sequence and weekdays. This summary can start a term before
students return. For example, the 2027 eastern summary starts on 28 January,
while the annual page gives 3 February for students. Prefer annual pages.
Blocked requests, unexpected redirects and changed layouts give errors.

Education NSW robots.txt excludes /search, which this lookup does not use.
