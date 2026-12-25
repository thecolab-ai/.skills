# Axial Appliance Servicing Ltd

- Primary source: https://axial.co.nz/shop/
- Authentication: none
- Last verified: 2026-12-23

One GET of https://axial.co.nz/wp-json/wc/store/v1/products with search
or sku, offset and selected public fields. A sixth product indicates
another page. Check NZD, minor units, sale fields and stock flags.
The stock class can be present without stock text. Reject price ranges
and ambiguous SKU responses. No dated price history or cache.
An empty list prompts a second GET of the same address with `_envelope=1`,
which makes WordPress put `X-WP-Total` in the reply.

[Terms](https://axial.co.nz/terms-conditions/) limit viewing to personal
use. No commercial reuse rights identified. The fixture retains the
response structure with illustrative values.
