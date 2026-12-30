# Source notes

- Primary owner: Meat Direct Limited
- Primary source: https://meatdirect.co.nz/product-sitemap.xml
- Data licence: Copyright Meat Direct Limited. No open licence found
- Declared outbound hosts: meatdirect.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read one product sitemap and, for price only, one listed product page.
The index contained 171 products at verification. Require one shop root and at least 100 product entries.
Skip malformed or repeated product entries. A product page date must
agree with the index. A dated shop root alone lists no product URLs. No known update schedule. The slug can contain an old
weight that contradicts the present title.

Require the shop notice above the navigation. Read plain prices, marked
discounts and ranges including GST. Match WooCommerce visible variants
to their option labels and check the extremes against the printed prices.
The store emits long binary floating-point approximations of some amounts.
Reject deviations from whole cents greater than 0.00000001 NZD.
Skip hidden or malformed variants and all repeated option combinations.
Each retained price must fall inside
the displayed range. Require both extremes when all variants are readable.
Dynamically loaded options and unknown layouts can stop lookups. Pack
notes come from matching sentences and attached lists in the description tab.

The terms cover pricing and weighed products. Fixtures retain abbreviated
markup with sample products, prices and notice text.

Both price and find exit 6 if the product sitemap contains only the shop root. A missing slug exits 2 on a complete index and 6 when links were skipped.
