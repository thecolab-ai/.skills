# Magnetic Island ferry source

- Primary source: https://www.sealink.com.au/magnetic-island/ferry-information/timetable/
- Authentication: none
- Last verified: 2026-12-23

One HTML page contains the weekly table, a holiday footnote table and
accordion sections with special timetables. Preserve the printed day
ranges, time punctuation, asterisks and heading dates. Require both
departure columns and all 17 regular rows. There is no independent
total for the changing event tables. No booking or PDF requests.

The trimmed markup fixture uses substitute times and an example event.
Run scripts/test_contract.py offline and scripts/smoke_test.py for one
live timetable request with Python 3.
