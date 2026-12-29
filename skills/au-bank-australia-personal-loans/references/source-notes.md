# Source notes

- Primary owner: Bank Australia
- Primary source: https://public.cdr.bankaust.com.au/cds-au/v1/banking/products
- Data licence: Public CDR product data. General redistribution rights unconfirmed.
- Declared outbound hosts: public.cdr.bankaust.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Use Get Products v5 with effective=CURRENT and product-category=PERS_LOANS.
Require complete single-page counts, one exact product and a matching
Get Product Detail v7 response by ID. No customer data or login. The API
host returned 404 for robots.txt. No update schedule assumed.

latest_data is the product's lastUpdated timestamp with source offset.
It can differ from a rate's effective date. Warn after 90 days. The CLI
retrieves the CDR feed only. The comparison examples and conflict notes
come from the linked product pages at verification. The EV residency
warning applies to an AU residency rule in the car feed. Recheck on changes.

The fixture uses the trimmed car response structure with illustrative
figures, ID and wording. Never use fixture rates as current data.

A verified empty personal loan catalogue exits 0 with `results: []`. Unreadable data still exits 6.

[CDR pagination](https://consumerdatastandardsaustralia.github.io/standards-archives/standards-1.35.1/#pagination)
requires zero pages for zero records. Check the returned self link against
the requested catalogue. Bank Australia returned HTTP 422 Invalid Page for
an updated-since probe. That error cannot establish an empty catalogue. The
empty fixture uses the documented zero counts and the live catalogue's self link.
