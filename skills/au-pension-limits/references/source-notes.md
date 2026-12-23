# Source notes

- Primary owner: Services Australia
- Primary source: https://www.servicesaustralia.gov.au/assets-test-for-age-pension?context=22526
- Data licence: CC BY 4.0 for covered material
- Declared outbound hosts: www.servicesaustralia.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the three assets tables or the cut-off section on the
[income test page](https://www.servicesaustralia.gov.au/income-test-for-age-pension?context=22526).
Each page is unpaginated. Robots permits these paths with a 10-second delay.

Check visible and structured revision dates. As a freshness guard require
a revision on or after the latest 20 March, 1 July or 20 September in
Canberra (Australia/Sydney). Require the same review date in the dated
asset cut-offs. Reject changed conditions and any missing combined-income
qualifier. Table errors leave independently verified schedules available.

Fixtures trim those sections and dates. © Commonwealth of Australia,
Services Australia. Run scripts/test_contract.py offline and
scripts/smoke_test.py for a live assets check. Exit 2 means invalid input,
3 missing time zone data, 4 blocked or rate limited, 5 fetch failure,
6 changed, stale or unverifiable data.
