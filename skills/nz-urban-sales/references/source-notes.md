# Source notes

- Primary owner: Urban Sales
- Primary source: https://www.urbansales.co.nz/
- Data licence: All rights reserved. See SKILL.md.
- Declared outbound hosts: www.urbansales.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Use the NZ storefront's predictive search at `/search/suggest.json`. Read
`/products/{handle}.json` for the SKU and NZD price in
decimal dollars. Verify the canonical URL and SKU on the public product page.
The HTML and product feed are separate snapshots. No cache is used.

The product dimensions panel can include seat or other measurements. Within
the package panel, repeated package numbers or quantities that disagree with
the total are errors. Stock and dispatch labels come from the server-rendered
page only. Personalised shipping and later dynamic updates are not read.

The product feed’s updated_at follows retrieval time, so it cannot date a product change.

A verified empty lookup exits 0. The source and retrieval time remain available even when no records are listed.
