# Source notes

- Primary owner: Merlo Coffee
- Primary source: https://www.merlo.com.au/collections/coffee-beans
- Data licence: Merlo Coffee Pty Ltd and/or its suppliers, all rights reserved. https://www.merlo.com.au/policies/terms-of-service
- Declared outbound hosts: www.merlo.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read /collections/coffee-beans/products.json with limit=100 and page
starting at 1. Require an empty terminating page within six requests,
after a page with fewer than 100 products.
Reject repeated products. Pack and grind are the first two options.
Check each title against them. Do not generate missing combinations.
Treat gaps in positions or a possible 250-variant cap as uncertain
coverage. Unreadable products make the total unknown.

Prices are decimal dollar strings in the Australian store currency.
The feed omits currency. The storefront and product offer metadata
on /products/espresso and /products/private showed AUD at verification.
Availability is the variant available flag. Refresh cadence unknown.


The fixture uses trimmed feed fields with synthetic names and values.
JSON uses scripts/provenance.py. An empty collection exits 6,
because the feed gives no count to confirm it. Exit 2 for invalid input or no match among
listed products,
4 for access or rate limits, 5 for outage, 6 for unverifiable data
including a search with no match in a partial response.

All variant timestamps matched retrieval to the second on the live feed. Treat them as feed metadata only. Missing or invalid timestamps are null.
