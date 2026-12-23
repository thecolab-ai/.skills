# Wellington Cable Car Limited

- Source: https://www.wellingtoncablecar.co.nz/timetable-fares
- Authentication: none
- Last verified: 2026-12-23

One HTML document contains the ordinary hours, four visitor fare tables,
the schedule and eligibility panels. Require all table headings. Match
the day groups or passenger classes and check display formats before
returning that section. Preserve the seasonal banner and timetable links.
The operator can replace the holiday file without dating the fare tables.

`scripts/provenance.py` supplies the JSON envelope. The publication date
is unknown (`source_date` is null). Input errors exit 2, access blocks
and rate limits 4, network failures 5 and changed or incomplete tables 6.

Run `python3 scripts/test_contract.py` offline and `python3 scripts/smoke_test.py`
for both parsers with one live request. The fixture trims the table layout
and replaces times, prices and explanatory content with synthetic examples.
