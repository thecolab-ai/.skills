# Source notes

- Primary owner: BrewShop
- Primary source: https://www.brewshop.co.nz/
- Data licence: © Brewshop.co.nz. No open licence identified.
- Declared outbound hosts: www.brewshop.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read the public NZ category HTML, one page per request. Use the canonical
URL, category heading, body currency, active page, adjacent links and
product grid. Expect 12 cards when a next page is linked. The final page
may be shorter. The site gives no verified category total.

Keep the current amount separate from the optional non-sale field.
Ignore MSRP and empty hidden price fields. Read the card's brand label. Compare
the image and name links. Read the order label as text without following
any action links. The fixture trims card markup and substitutes product
identifiers and names. The site's robots.txt specifies a ten-second crawl
delay for listed agents. No search endpoint or faceted filter is used.

A verified empty listing exits 0. No products listed in this category. Stock unknown.
