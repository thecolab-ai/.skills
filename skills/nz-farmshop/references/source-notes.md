# FarmShop NZ

- Primary source: https://www.farmshop.co.nz
- Authentication: none
- Last verified: 2026-12-23

FarmShop publishes Shopify collections and product variants without a login. The [terms](https://www.farmshop.co.nz/pages/terms-conditions) cover GST, prices, orders and availability. No open licence is stated. The fixture retains only factual identifiers, labels, prices, availability and timestamps from the public feeds, plus the storefront count element. The [robots file](https://www.farmshop.co.nz/robots.txt) restricts some sorting and filter URLs. These lookups use plain collection paths and feed paging.

The collection index uses pages of 250 through the first short page, bounded at five pages. The index's product counts can include items absent from the storefront. On 23 December 2026, the JOLT index count was 139 while the public page and product feed both showed 71. The skill uses the visible count from the selected collection page, requests pages of 50 and checks the number of unique products. It rejects missing counts, empty collections, collections over 500 products and potentially capped lists of 100 or more variants per product.

The source labels product timestamps as updates, but live samples changed with each request. The CLI rejects product feeds with timestamps older than two days as a conservative local check. Collection timestamps can be older because they describe the categories themselves. No cached prices are used.
