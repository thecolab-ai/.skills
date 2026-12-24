# SeaLink Kangaroo Island

- Primary source: https://www.sealink.com.au/kangaroo-island/timetable/
- Authentication: none
- Last verified: 2026-12-23

One HTML document supplies two standard timetable tables with effective
dates, coach footnotes and a separate check-in and crossing note.
Require a common start date, both direction labels and all eleven
departures per origin observed at verification. A size change needs
review. No date-specific calendars or current fare amounts are returned.
The Christmas caveat records a separate fares page check on the verification
date. Only the timetable is fetched at runtime.

The trimmed markup fixture uses substitute times, duration and dates.
Run scripts/test_contract.py offline and scripts/smoke_test.py for one
live check with Python 3.
