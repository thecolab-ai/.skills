# Source notes

- Primary owner: Beds4U
- Primary source: https://beds4u.co.nz/
- Data licence: No open licence identified. Written permission required to copy site content.
- Declared outbound hosts: beds4u.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use /search/suggest.json for product suggestions. For one handle match
/products/{handle}.js to /products/{handle}.json by product and variant
IDs. Verify both prices in integer cents against the NZD strings, plus
SKU and option values. An absent comparison can be null in the first
feed and an empty string in the second. Use the per-option availability
flag. Product updated_at can reflect retrieval, so latest_data is null. No refresh schedule stated.

Reject inconsistent product identities, counts and lists of 250 or
more where truncation is possible. Skip and identify isolated bad rows.
The trimmed structure uses illustrative values and reversed variant
order. It contains no seller descriptions or images.
