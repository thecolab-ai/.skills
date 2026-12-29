# Source notes

- Primary owner: FIL Furniture
- Primary source: https://filfurniture.co.nz/wp-json/wc/store/v1/products
- Data licence: Commercial website terms
- Declared outbound hosts: filfurniture.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use one read-only WooCommerce Store API request. WordPress `_envelope=1`
includes HTTP status, totals and the catalogue-wide Last-Modified Unix time.
As a freshness check, flag dates older than 30 days and reject dates over five minutes
ahead. Recheck live before relying on a price.

Only simple listings with a single positive NZD amount in cents are
supported. The raw stock text preserves counts and back-orders. Condition
and location come from product attributes. Missing optional fields stay
unknown. Repeated product IDs on one page are excluded together. Results
can shift across requests.

The fixture keeps the shape of two chair and desk listings with sample
identifiers. Tests refresh the catalogue timestamp in memory.
