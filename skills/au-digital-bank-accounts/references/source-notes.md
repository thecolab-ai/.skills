# Source notes

- Primary owner: ING Australia, Macquarie Bank, Ubank and Up
- Primary source: https://id.ob.ing.com.au/cds-au/v1/banking/products
- Data licence: Public Consumer Data Right product reference data. General reuse rights unconfirmed.
- Declared outbound hosts: id.ob.ing.com.au, api.macquariebank.io, public.cdr-api.86400.com.au, api.up.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27
The [CDR Register](https://api.cdr.gov.au/cdr-register/v1/all/data-holders/brands/summary)
lists these product API hosts. Read GET /cds-au/v1/banking/products with
x-v 5, effective=CURRENT, product-category=TRANS_AND_SAVINGS_ACCOUNTS
and page-size=100. Require one page with matching total and no next link.
Append only a verified productId from this response and use x-v 7 for
[product detail](https://consumerdatastandardsaustralia.github.io/standards/#get-product-detail).
Preserve detail fields other than card art. The account name, brand, ID,
category, last update and boolean tailored flag must agree. When detail links
are supplied, check the self link against the selected product and reject
pagination. Check conditions on each rate and on its individual tiers.

No fixed refresh schedule is assumed. Warn for future or over 90 day old
updates. Some Macquarie catalogue and detail effectiveFrom timestamps differ
within one UTC day. Report both when both starts have passed. A changed
start date or inconsistent end prevents a verified match. No personal data
endpoints are queried. Fixtures use invented product data and terms.

A verified response listing no accounts succeeds with empty results.

On 26 December 2026 all four banks returned products=[], totalRecords=0 and totalPages=0 with the [Get Products](https://consumerdatastandardsaustralia.github.io/standards/#get-products) filter updated-since=2026-12-26T17:00:00Z added to the usual query. The empty fixtures retain each bank’s links. Macquarie omits filters from its self link, so validate the actual final request URL independently.

For introductory deposit rates, the [CDR standards](https://consumerdatastandardsaustralia.github.io/standards/#bankingproductdepositratev2)
use `additionalValue` for the duration. The warning checks whole-month
durations against explicit numeric phrases such as “for a period of 4 months”
in `additionalInfo`. Other wording can escape detection. Payment frequency
is a separate field.
