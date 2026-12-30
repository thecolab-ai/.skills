# Source notes

- Primary owner: ITM Stratford
- Primary source: https://www.itmstratford.co.nz/
- Data licence: No open licence stated
- Declared outbound hosts: www.itmstratford.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The public WooCommerce Store API under `/wp-json/wc/store/v1/products` supports name searches and SKU filters. Searches read `collection-data` for matching stock counts and then one product page. Only a verified zero count allows a second spelling. SKU lookup tries the literal code first. Only an empty list allows a retry with typographic dashes converted to hyphens and outer smart quotes removed. Counts and contents can change between requests. SKU lookup verifies the result and reads the product page modification timestamp. No caching.

Only simple listings with a single positive NZD price are supported. The CLI checks integer cents against the GST-inclusive display price and requires an explicit unit. It skips variable listings, missing units and inconsistent flags. Paging uses the source page length including skipped listings. An entirely unreadable page, unexpected page size or conflicting product order fails. It never uses hidden inventory fields.

The JSON envelope uses `scripts/provenance.py`. Exit 2 means invalid input, an inexact SKU or a page past the end, 4 blocked or rate limited, 5 unavailable and 6 changed or unsupported product data.

A confirmed empty search succeeds (exit 0) with an empty results list. Stock remains unknown.
