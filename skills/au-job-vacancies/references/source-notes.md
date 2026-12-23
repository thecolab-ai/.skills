# Source notes

- Primary owner: Australian Bureau of Statistics
- Primary source: https://www.abs.gov.au/statistics/labour/jobs/job-vacancies-australia/latest-release
- Data licence: CC BY 4.0
- Declared outbound hosts: www.abs.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET reads the quarterly release. There is no paging. Each original
state and territory table must end with the release's reference month.
Check the units and all eight columns in all three tables before selecting
a state. Exclude percentage change tables and national adjusted series.

Reject a release after its earliest listed next release day, a reference
month starting more than 180 days ago or future observations. A blocked
request exits 4, connection failures 5 and schema or date failures 6.

The fixture trims the Australian Bureau of Statistics August 2026 release
to the date fields and final rows of the three tables (CC BY 4.0).
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` to check
the fixture and one live release.
