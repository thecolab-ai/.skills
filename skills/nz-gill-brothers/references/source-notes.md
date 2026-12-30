# Source notes

- Primary owner: Gill Brothers Farm Produce
- Primary source: https://gillbrothers.co.nz/
- Data licence: © Gill Brothers Farm Produce. All rights reserved
- Declared outbound hosts: gillbrothers.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public GET for the homepage WooCommerce product table. Check headers,
page number and total, quantity one, simple product class, stock status,
product URL and title. Skip every row sharing a duplicate product URL
because prices or stock flags may conflict. Read the optional product_description block in
the Products cell. Report isolated failures by row and product name. The button text can say Add to cart even for an
out-of-stock row. No buttons or product links are followed.

Read prices from the Price column. For a markdown require agreement
between the visible amounts and the screen reader amounts. Compare
against Total Price and any dollar amounts in the title. Flag conflicting
or missing units. At verification the table had 105 rows. Product pages
confirmed NZD, a Pakchoy markdown and an out-of-stock kiwifruit listing
with conflicting kg and g labels. Other shop sections can list products
outside this table. The fixture trims the markup and uses sample names.

A complete table with matching zero totals exits 0. Stock is unknown.
