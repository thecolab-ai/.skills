# Source notes

- Primary owner: Services Australia
- Primary source: https://www.servicesaustralia.gov.au/how-much-austudy-you-can-get?context=22441
- Data licence: CC BY 4.0 for covered material
- Declared outbound hosts: www.servicesaustralia.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

By default use Basic rates on the main page and the first table under personal
income on the [income page](https://www.servicesaustralia.gov.au/income-tests-for-austudy?context=22441).
The other options read the higher rate table on the same
rates page or the second personal income table on the same income page.
Check each table's conditions independently. The second income table also
uses the general gross income definition and band boundaries. Only the
basic table has an effective date. Both pages are unpaginated. Robots allows these paths with a 10-second delay.

Read the basic effective date from the heading. Compare it (or the page
revision for undated schedules) to the Canberra calendar (Australia/Sydney).
Warn on previous-year information or future rates. Cross-check dateModified
against the visible revision date. Check band boundaries
against the income conditions and each rule. Trim a trailing comma in
the first income label. Withhold duplicate or unverified situations.

Fixtures extract headings, paragraphs, tables and revision dates.
© Commonwealth of Australia, Services Australia. Run scripts/test_contract.py
offline and scripts/smoke_test.py for one live basic schedule check.
Exit 2 means invalid input, 3 missing time zone data, 4 blocked or rate
limited, 5 fetch failure and 6 changed or unverified data.
