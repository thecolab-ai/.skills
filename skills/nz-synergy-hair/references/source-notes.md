# Source notes

- Primary owner: Synergy Hair NZ
- Primary source: https://www.synergyhair.co.nz/collections/sale
- Data licence: © Synergy Hair Ltd. Personal non-commercial temporary viewing only.
- Declared outbound hosts: www.synergyhair.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET of the NZ sale collection. Match the canonical URL, active
currency, collection total, cumulative viewed count and adjacent page
links. Expect 12 products per full page. Use only the main product grid
and exclude the separate favourites. Match name and image links, require
an explicit sale price and crossed-out regular price, and preserve badges.
Do not infer availability from the absence of a sold-out notice.

The product fixture uses sample names, links, counts and prices. The empty
fixture preserves the zero-result panel seen with `filter.v.price.gte=987654`. No refresh schedule was identified.

The price filter showed a zero count and the “No products found” panel.
The earlier empty-grid fixture also requires zero in the header, grid total
and viewed count. No unfiltered zero was observed. Stock is unknown.
