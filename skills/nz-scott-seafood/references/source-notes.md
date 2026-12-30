# Source notes

- Primary owner: Scott Seafood
- Primary source: https://scottseafood-orders.co.nz/collections/fresh-products
- Data licence: No explicit reuse licence identified
- Declared outbound hosts: scottseafood-orders.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read one collection page for currency, counts and any holiday ordering
banner, then the matching Shopify products.json?limit=250. Reject 250
or more products, inconsistent product totals and stock
filter schema changes. Warn on feed timestamps more than two days old.
Identify unreadable products and variants in partial results. Suppress stock when counts cannot be verified. Variant updated_at appears to refresh with the feed. Cadence unknown.

At verification the frozen shellfish filter counts (38 in, 23 out)
differed from the feed (36 in, 25 out), counting mixed products both
ways. Keep prices and suppress all availability in that case. Fresh
snapper's 250G - 300G option had shipping grams of 500. Use only option
and product titles. Fixtures trim public fields and shorten the banner.

All 196 variants shared the request time on 24 December 2026. Treat updated_at as a feed timestamp only.

The empty fixtures come from `/collections/xmas-specials` and its `products.json?limit=250` feed. The page reported zero products and “No products found.” with no stock filters. The feed returned an empty products array. Both responses must agree. Checked 26 December 2026.
