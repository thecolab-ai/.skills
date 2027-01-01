# Source notes

- Primary owner: Green Gadgets NZ
- Primary source: https://shop.greengadgets.co.nz/
- Data licence: Copyright Green Gadgets NZ. No open licence identified.
- Declared outbound hosts: shop.greengadgets.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Predictive search uses /search/suggest.json with product results only.
Its price_min and price_max are decimal amounts on the NZ storefront.
These include unavailable variants. Check the product feeds for a specific
option. The title check ignores accents, quotes and dash styles.
For one handle, match /products/{handle}.js availability and integer
cent prices to /products/{handle}.json by product and variant IDs.
Verify option values, SKUs and NZD prices before filtering. Reject
inconsistent list lengths and counts at the 250-variant boundary.
Report isolated failures by variant ID and position. Exclude all copies
of a repeated variant ID or conflicting suggestion handle. Never infer
availability from the minimum price. No stated refresh schedule.

Fixtures preserve the feed shapes with illustrative values and reversed
variant order. No descriptions, images or customer information included.

The product feed’s updated_at changed with each request and cannot date the listing.

A verified response listing no suggestions succeeds with empty results.

The empty.json fixture is the full public suggestion reply for zzqxwv89137.
