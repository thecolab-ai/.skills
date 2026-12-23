# Source notes

- Primary owner: Services Australia
- Primary source: https://www.servicesaustralia.gov.au/how-much-age-pension-you-can-get?context=22526
- Data licence: CC BY 4.0 for covered material
- Declared outbound hosts: www.servicesaustralia.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public page, no pagination. Check both tables before filtering.
Require the service's headings, period, tax basis, transitional note and
component labels. Check component sums against each published total with
decimal arithmetic. Return the original dollar amounts, including totals
printed without cents.

Compare visible and machine-readable page dates. Reject future dates
and revisions older than the most recent scheduled adjustment on the
Canberra calendar (Australia/Sydney). No separate rate validity interval
is given on the page.

Run scripts/test_contract.py offline and scripts/smoke_test.py for fixture
checks and one live read. JSON uses scripts/provenance.py. Exit 2 means
invalid filters, 3 missing time zone data, 4 blocked or rate limited,
5 network error and 6 changed, stale or incomplete data.
