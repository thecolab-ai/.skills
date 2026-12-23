# Public timetable exports

- Primary source: https://www.portauthoritynsw.com.au/cruise/sydney-harbour/sydney-harbour-cruise-schedule
- Authentication: none
- Last verified: 2026-12-23

Each cruise page links to a single XLSX file on webservices.portauthoritynsw.com.au.
The port codes are AUSYD (Sydney), AUQDN (Eden) and AUNTL (Newcastle).
Public schedule pages display local dates and times, with the year sometimes
omitted on departure. Read both full Excel date values from the workbook.
Reject invalid headers, row gaps, missing cells, multiple sheets, ambiguous
or nonexistent local times, exports older than 24 hours and schedules with
no remaining calls from today. The publisher gives no coverage guarantee.

The fixture uses the export headings with invented rows in a minimal test
workbook. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py`
for one live Sydney probe with Python 3.
