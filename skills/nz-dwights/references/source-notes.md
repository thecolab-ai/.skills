# Source notes

- Primary owner: Dwights Outdoors
- Primary source: https://dwights.co.nz/
- Data licence: No open licence identified.
- Declared outbound hosts: dwights.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Request /collections/{handle}?country=NZ&page=N. Without the country
parameter prices can be localised. Require NZD in Shopify.currency and
check the canonical link, published total and next link. The server
renders a fallback grid of up to 28 cards per page. Its positions can
skip items in the product directory. Report those gaps and any unreadable
cards. Use the current amount, never the saving. Availability is the
card's data-dw-product-available flag. No update schedule published.

The trimmed HTML fixture uses example names and paths, preserves the
price labels and models a directory entry with no matching card.

A complete first listing with a verified zero count exits 0. A missing count or conflicting rows remain source errors.
