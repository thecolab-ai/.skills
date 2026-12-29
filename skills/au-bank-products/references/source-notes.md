# Source notes

- Primary owner: CommBank, ANZ and NAB
- Primary source: https://api.commbank.com.au/public/cds-au/v1/banking/products
- Data licence: Unknown; verify the source's reuse terms
- Declared outbound hosts: api.commbank.com.au, api.anz, openbank.api.nab.com.au, www.commbank.com.au (verification link only)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Use the CDR GET products endpoint with x-v 5, effective=CURRENT and
page-size=100. Other bank roots are https://api.anz/cds-au/v1/banking/products
and https://openbank.api.nab.com.au/cds-au/v1/banking/products. Check totalRecords,
totalPages, self and next across up to 20 pages. The catalogue total
includes skipped products. The returned count includes only readable matches.
An incomplete catalogue cannot establish a missing ID or search term. Construct URLs locally.
Keep the page size fixed. NAB's order varied with page size in testing.
Check the next link against the expected page before requesting it.
Read one [product detail](https://docs.commbank.com.au/open-banking/products/get-product-detail/)
by appending its listed ID and using x-v 7. The fixture trims a public ANZ
Progress Saver response to selected fields and a single fee.
Check the [CDR rate tier and condition fields](https://consumerdatastandardsaustralia.github.io/standards/#bankingproductratetierv4)
on both deposit and lending rates. A tier needs a name, unit and numeric
lower bound. Check the upper bound when present. A condition without a
rateApplicabilityType, even inside a tier, invalidates the entire rate.

No fixed update schedule assumed. Old timestamps can reflect unchanged
products. CommBank sometimes reports future lastUpdated times. Retain the
source value and flag future latest_data. Never infer a rate's validity
from that field. Exit 2 for invalid input or no match, 4 for blocked or
rate limited, 5 for unavailable and 6 for malformed or incomplete data.

CommBank and NAB returned HTTP 403 for robots.txt, so their crawler rules could not be verified.

A verified list with zero products exits 0. Check the source before assuming there are none.
