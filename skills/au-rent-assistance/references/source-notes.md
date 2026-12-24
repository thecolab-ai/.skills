# Source notes

- Primary owner: Services Australia
- Primary source: https://www.servicesaustralia.gov.au/how-much-rent-assistance-you-can-get?context=22206
- Data licence: CC BY 4.0 for covered material
- Declared outbound hosts: www.servicesaustralia.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read both tables on one page. Require the exact column meanings,
cross-check the visible revision with dateModified and reject revisions
before the most recent 20 March or 20 September update in Canberra
(Australia/Sydney). The update date is a page date.

Use decimal arithmetic to check the published maximum against 75 cents
per dollar above the threshold, allowing half a cent for rounding. Never
derive a replacement for a missing rate. Track unverified situations by
schedule. The fixture trims the page to the dates, rule and two tables.

Run scripts/test_contract.py offline and scripts/smoke_test.py for
fixtures plus one live page. Exit 2 means invalid input, 3 missing time
zone data, 4 blocked or limited, 5 network failure, 6 changed, stale or
unreadable data. © Commonwealth of Australia, Services Australia.
