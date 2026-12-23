# Source notes

- Primary owner: The Meat Box Ltd
- Primary source: https://www.themeatbox.co.nz/collections/all-meat
- Data licence: No open licence stated
- Declared outbound hosts: www.themeatbox.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The collection HTML gives a product count. Read the corresponding
`products.json` in pages of 250 up to 1,000 products. A duplicate handle,
count mismatch, missing visibility tags or changed variant structure fails the
lookup. This covers one collection at a time. The wider feed includes entries
that do not appear in the storefront. Exclude hidden tags and hide-boost.

These collections publish one default variant per product. The detail lookup
checks the heading, Open Graph price and currency and first product offer
against the feed. Its subtitle is the pack label, which can differ from
Shopify's grams field. Later offers may refer to other items in a box.
The 24-hour stale warning is a local precaution. No refresh interval is stated.
