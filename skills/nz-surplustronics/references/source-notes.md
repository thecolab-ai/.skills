# Source notes

- Primary owner: Sound Division NZ
- Primary source: https://surplustronics.co.nz/
- Data licence: © Sound Division. All rights reserved.
- Declared outbound hosts: surplustronics.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET per call. Check query, result count and current page against
the search cards. Preserve the shop's ordering and original query.
Compare the SKU locally. Use the price panel after the card link for
`price_nzd_incl_gst` and optional `regular_price_nzd_incl_gst`. Savings
badges can contain other dollar amounts. If the panel is unreadable,
keep the product link and flag the missing price.

A single product page has one NZ Product offer.
Check the offer URL and currency. The displayed price must match the
GST-inclusive Buy 1+ row. On sale pages the structured offer may still
show the higher regular price. Accept that difference only when the page
shows that same amount crossed out beside the current price.
Keep each subsequent displayed threshold. Stock comes from the store
labels, since the offer has no branch split. No publication date.

The fixtures use trimmed markup with sample handles and product codes.

A confirmed empty first page exits 0 with `results: []`. Inconsistent results exit 6.
