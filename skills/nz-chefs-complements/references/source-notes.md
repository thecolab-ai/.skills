# Source notes

- Primary owner: Chef's Complements
- Primary source: https://www.chefscomplements.co.nz/wp-json/wc/store/v1/products
- Data licence: Copyright Chef's Complements and suppliers. Personal, non-commercial use only. Credit and link to the original.
- Declared outbound hosts: www.chefscomplements.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

One public WooCommerce Store API GET per page. The WordPress
`_envelope=1` parameter exposes the response status, X-WP-Total,
X-WP-TotalPages and Last-Modified in the JSON reply. Check the
inner status even when HTTP succeeds. Update cadence unknown.

Use price_html for visible amounts. A promotion can leave the numeric
price field unchanged even when the product page and price_html show
a discount. Ignore duplicate screen reader prices. A backordered
product can have is_in_stock set to true. Check is_on_backorder first
and compare with the stock class.

Fixtures use trimmed markup and illustrative product data. No product
images or descriptions are bundled.
