# Source notes

- Primary owner: Krispy Kreme Australia
- Primary source: https://www.krispykreme.com.au/products
- Data licence: Krispy Kreme. Temporary personal viewing only. See website terms for restrictions.
- Declared outbound hosts: www.krispykreme.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET of the default online menu. No cookie, address, store or form
submission. Compare the category filter counts with each product grid
and reject unexpected pagination. Match the visible price to the same
product's price wrapper amount and finalPrice type. The From qualifier also appears with finalPrice. A separate From
wrapper has a blank type. Exclude the separate old-price block or Regular
Price span and discount percentages.
Only report a pack label when shown. Read no other product endpoints.

The listing has no effective date. Do not cache. Use the site for
personal viewing only. Fixtures use the observed HTML structure with
fabricated names and prices as well as a reduced capture of the From and
Regular Price layout.

The site’s robots.txt asks for ten seconds between requests.
