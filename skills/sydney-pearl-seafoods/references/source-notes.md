# Source notes

- Primary owner: Pearl Seafoods Pty Ltd
- Primary source: https://pearlseafoods.au/products.json
- Data licence: All rights reserved, no open licence identified
- Declared outbound hosts: pearlseafoods.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read one [public products feed](https://pearlseafoods.au/products.json?limit=250).
At verification it returned 110 products, 233 variants and no second page.
Collection metadata counted more products than the public feed, so report
only the feed scope. Reject a saturated page or a product with 100 or
more variants to avoid silently returning a subset. No update cadence given.

The Australian retail site declares AUD. Checked [prawn cards](https://pearlseafoods.au/collections/prawns)
and [oyster options](https://pearlseafoods.au/products/fresh-sydney-rock-oysters)
against variant prices, including the selected five-dozen price and currency.
Use price, never compare_at_price or shipping weight. A page can include
conflicting availability messages and booking cutoffs. The feed flag alone
does not establish that an order can be fulfilled.
The trimmed variant fixture substitutes sample labels, identifiers and
amounts. See [retail terms](https://pearlseafoods.au/policies/terms-of-service).

Two requests showed the same prices with variant timestamps tracking the request time. Leave `variant_updated_at` null.
