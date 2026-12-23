# Calendar source

- Authentication: none
- Last verified: 2026-12-23

The fixture preserves the 2027 table and the update marker from the
[annual calendars](https://www.vic.gov.au/school-term-dates-and-holidays-victoria),
retrieved 23 December 2026. © Copyright State Government of Victoria, CC BY 4.0.

Each table has a year caption and three columns. The Term 1 start cell
contains two dates. Check weekday names against the caption year and preserve
the student exception when updating the parser. Other linked calendars and
the changing summary cards are outside this lookup.

Run `scripts/test_contract.py` for offline cases and `scripts/smoke_test.py`
for one live current-year table. The CLI reports invalid years with exit 2,
blocks with 4, network failures with 5 and inconsistent source data with 6.
