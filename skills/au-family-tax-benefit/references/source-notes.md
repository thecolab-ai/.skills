# Source notes

- Primary owner: Services Australia
- Primary source: https://www.servicesaustralia.gov.au/family-tax-benefit-part-payment-rates?context=22151
- Data licence: CC BY 4.0 for covered material
- Declared outbound hosts: www.servicesaustralia.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

[Part B](https://www.servicesaustralia.gov.au/family-tax-benefit-part-b-payment-rates?context=22151)
has a different payment basis from Part A. Each page has one
unpaginated maximum rate list. Read the amount and condition
from the same item, validate the introductory payment basis and
keep the Part A base rate separate. Exclude yearly supplements.

Require matching structured and visible page revision dates in
the current Australian financial year through today in Canberra
(Australia/Sydney). The changeover is 1 July. The pages do not
give separate effective dates for these fortnightly rates.
`latest_data` is the page revision. Robots permits these paths.

Fixtures trim the rate paragraphs, lists, Part B parental leave
condition and dates. Run scripts/test_contract.py offline and
scripts/smoke_test.py for fixture checks plus one live Part A request.
Exit 2 means invalid input, 3 missing time zone data, 4 blocked or
rate limited, 5 fetch failure and 6 changed or unverified data.
© Commonwealth of Australia, Services Australia.
