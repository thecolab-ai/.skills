# Source notes

- Primary owner: Feed Central
- Primary source: https://feedcentral.co.nz
- Data licence: Personal use, https://feedcentral.co.nz/pages/terms-conditions
- Declared outbound hosts: feedcentral.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Read the canonical HTML collection count and the public collection products.json feed in pages of 50. The general collection index can count products absent from retail pages. Require the retail count to match all pages, distinct IDs, option ownership and product tags. Reject unsupported collections over 500 products and repeated product IDs or handles that could signal repeated pages. Skip products with potentially truncated option lists. The fixture retains feed and count structure with invented items and amounts.

Variant timestamps track the feed request. Product update dates are unknown, so `updated_at` and `meta.latest_data` are null. Report unreadable variants and products with unverified restrictions as skipped. Product-level pickup and preorder tags are separate from variant-level availability. The wheat bran page displayed “Pre-Order Only” while the feed flag was true. Also check standalone pickup-only and preorder-only labels in description blocks. The compressed meadow hay page showed an in-store-only button while the feed flag was true and the product tagged for pickup. The warning reflects that possibility for pickup tags. The lookup does not fetch individual product pages. Use vendor as listed and never infer pack size from shipping weight or URL slugs. Do not infer conditions from general prose. The price field uses decimal NZD, including GST under the [store terms](https://feedcentral.co.nz/pages/terms-conditions). Ignore theme discount calculations, which can display template errors.

For repeated variant IDs, keep one copy if all reported fields agree. Withhold all conflicting copies and identify each skip. A repeated valid product ID or handle still fails the collection even when another field is damaged.

No cache. Exit 2 for invalid filters or no match, 4 for blocks and rate limits, 5 for unavailable data and 6 for incomplete pages, unverifiable matches or format changes.

The store’s robots.txt restricts collection URLs with sorting, combined filters or plus signs, which this lookup avoids.

The empty fixtures come from the public merch collection. Its canonical page
showed 0 products and “No product found”, and its first JSON page contained
only an empty products array. Require all three before reporting none.
