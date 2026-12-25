# Source notes

- Primary owner: Highgrove Bathrooms
- Primary source: https://www.highgrovebathrooms.com.au/
- Data licence: No open data licence identified.
- Declared outbound hosts: www.highgrovebathrooms.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Each call makes one public read. Search uses Shopify predictive suggestions
at `/search/suggest.json` for title and SKU. Product reads the public
`/products/{handle}` page. The main product price and SKU must agree with
one structured AUD offer and the specifications must identify the same
product. Other colours or sizes may have separate pages. No update cadence
is stated. Fixtures contain only selected facts and reduced markup.
