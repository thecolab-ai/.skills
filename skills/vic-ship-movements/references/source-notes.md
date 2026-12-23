# Ports Victoria ship board

- Primary source: https://ports.vic.gov.au/marine-operations/ship-movements/
- Authentication: none
- Last verified: 2026-12-23

One HTML document contains five tables. Expected movements use month
names and 12-hour times, actual movements use year-first dates, and ships
in port use day-first dates. Keep all timestamps in Australia/Melbourne.
The two Actual sections and In Port display an update time. Require them to
agree and use this shared time for the hourly page, including its Expected
tables, which have no independent timestamp. Reject an update older than
three hours or over five minutes ahead of retrieval.

The fixture trims the 23 December board to one row per table and replaces
agency labels. Source adapted from Ports Victoria, © Copyright State Government
of Victoria. See [copyright exceptions](https://www.vic.gov.au/copyright) and
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one
live check with Python 3.
