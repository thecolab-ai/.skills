# Source notes

- Primary owner: SeaLink North Stradbroke Island
- Primary source: https://www.sealink.com.au/north-stradbroke-island/ferry-information/timetable/
- Data licence: Copyright Kelsian Group Limited, no open licence identified
- Declared outbound hosts: www.sealink.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public timetable has two departure columns in each section. The
terminal hours table following the FAQs is unrelated. Check headings,
row counts, times in order, footnote text and vessel keys. A separate
Christmas table can disappear after the festive period. Reject unknown
extra events. Use the exact WebPage URL in the JSON-LD graph for dateModified.
The operator uses a different offset there from the sailing times.
No refresh interval is stated.

The fixture uses the real heading structure and marker keys with
invented sailing times. Run scripts/test_contract.py offline and
scripts/smoke_test.py for a live passenger timetable check.
