# Source notes

- Primary owner: Unity Books
- Primary source: https://www.unitybooks.co.nz/
- Data licence: All rights reserved by Unity Books Wellington Ltd.
- Declared outbound hosts: www.unitybooks.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the public server-rendered HTML only. Cover tiles have Shopify product
identifiers. The same grid can occur twice for different display sizes. Use
the image alt text within the tile and deduplicate by product handle.

On `/products/{handle}`, the main element contains the two labelled paragraphs,
edition metadata and dollar amount. Require the NZD marker in the page state.
Require title, ISBN, price and both store labels. Format and publication date
can be absent. Reject ambiguous fields. Keep publication precision as displayed. The source does not
state an update cadence. Fixtures use trimmed markup with synthetic book data.

Only the two empty responsive grids with intact tabs can return zero covers.
The page may be incomplete. Book availability remains unknown.
