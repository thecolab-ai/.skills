# Source notes

- Primary owner: Services Australia
- Primary source: https://www.servicesaustralia.gov.au/how-much-jobseeker-payment-you-can-get?context=51411
- Data licence: CC BY 4.0 for covered material
- Declared outbound hosts: www.servicesaustralia.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The [income test page](https://www.servicesaustralia.gov.au/income-test-for-jobseeker-payment?context=51411)
has several reduction tables before the two income cut-off tables.
Only the latter two are selected. Payment rates are on the primary page.
Both pages are unpaginated. The fixtures keep selected tables, conditions
and page dates, with HTML identifiers and unrelated links removed.

Require matching visible and structured modification dates since the
latest scheduled payment adjustment on 20 March or 20 September in
Canberra (Australia/Sydney). Verify the payment table start date too.
Reject future dates, changed units and missing caveats. A missing label,
qualifier or dollar amount is never filled from a different situation.

Run scripts/test_contract.py offline and scripts/smoke_test.py for fixture
checks plus a live payment page. Exit 2 means invalid inputs, 3 missing time
zone data, 4 blocked or limited, 5 network failure, 6 changed or stale data.
© Commonwealth of Australia, Services Australia.
