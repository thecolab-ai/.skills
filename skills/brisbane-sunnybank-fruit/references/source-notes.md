# Source notes

- Primary owner: Sunnybank Fruit
- Primary source: https://sunnybankfruit.com.au/wp-json/wc/store/v1/products
- Data licence: Copyright Sunnybank Fruit, no open licence identified
- Declared outbound hosts: sunnybankfruit.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Use the public WooCommerce Store API with WordPress _envelope=1 to
retain the response status and pagination headers. Keep page first.
Check adjacent page numbers, page size and search or sale filters in Link without following those URLs, which
contain encoded separators. Validate product order, X-WP-Total,
X-WP-TotalPages and row count. The fixture trims a single product
response and replaces identifying values and amounts.

Simple products only. Require AUD minor unit 2. Compare sale, regular and
current fields before showing a sale. No date or refresh cadence found.
Checked [Cavendish](https://sunnybankfruit.com.au/shop/bananas-cavendish-1kg/)
(each despite URL), [milk](https://sunnybankfruit.com.au/shop/milk-maleny-dairies-full-cream-2l/)
and [carrots](https://sunnybankfruit.com.au/shop/carrots-each/) on 23 December
2026. See the [shop](https://sunnybankfruit.com.au/shop/) for copyright.
