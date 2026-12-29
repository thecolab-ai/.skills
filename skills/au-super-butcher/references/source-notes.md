# Source notes

- Authentication: none
- Last verified: 2026-12-27
Super Butcher publishes Shopify collection data at
[weekly](https://superbutcher.com.au/collections/this-weeks-specials/products.json?limit=100&page=1)
and [specials](https://superbutcher.com.au/collections/weekly-specials-cheap-meat/products.json?limit=100&page=1).
Read consecutive pages until an empty products array, with six requests maximum.
Reject repeats and potentially capped variant lists. There is no snapshot guarantee
between pages. The feed's shipping grams can be unrelated to the selling weight.
Use only the title and option for weight. Vendor and product type are separate Shopify labels. Product pages identify prices as AUD.

[Terms of service](https://superbutcher.com.au/policies/terms-of-service) restrict reproduction.
The fixture retains a subset of the public field structure with substitute values.

All 51 variants shared the request time on 24 December 2026. Treat updated_at as a feed timestamp only.

The shop’s robots.txt excludes sorted and combined collection filters, which this lookup avoids.

Both collections returned the exact reply in `empty.json` on page 2 with `limit=100` on 26 December 2026. The collection, limit and page must survive any redirect.
