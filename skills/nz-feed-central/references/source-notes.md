# Source notes

- Primary owner: Feed Central
- Primary source: https://feedcentral.co.nz
- Data licence: Personal use, https://feedcentral.co.nz/pages/terms-conditions
- Declared outbound hosts: feedcentral.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read the canonical HTML collection count and the public collection products.json feed in pages of 50. The general collection index can count products absent from retail pages. Require the retail count to match all pages, distinct IDs, option ownership and product tags. Reject unsupported collections over 500 products and potentially truncated option lists. The fixture retains feed and count structure with invented items and amounts.

Variant timestamps track the feed request. Product update dates are unknown, so `updated_at` and `meta.latest_data` are null. Report unreadable variants and products with unverified restrictions as skipped. Product-level pickup and preorder tags are separate from variant-level availability. The wheat bran page displayed “Pre-Order Only” while the feed flag was true. Also check standalone pickup-only and preorder-only labels in description blocks. Future Feeds Oaten Chaff had a pickup restriction in its description without a pickup tag. Do not infer conditions from general prose. The price field uses decimal NZD, including GST under the [store terms](https://feedcentral.co.nz/pages/terms-conditions). Ignore theme discount calculations, which can display template errors.

No cache. Exit 2 for invalid filters or no match, 4 for blocks and rate limits, 5 for unavailable data and 6 for incomplete pages, unverifiable matches or format changes.

The store’s robots.txt restricts collection URLs with sorting, combined filters or plus signs, which this lookup avoids.
